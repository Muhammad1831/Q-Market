from datetime import datetime
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.methods import SendMessage
from aiogram.types import CallbackQuery, Chat, Message, MessageEntity, PhotoSize, Update, User as TgUser

from bot.config import get_settings
from bot.db.base import create_all, make_engine, make_sessionmaker
from bot.db.models import Category, Product
from bot.handlers.admin.catalog import _prod_view, _rich_text
from bot.handlers.admin.panel import split_chunks
from bot.handlers.user.shop import product_text, safe_edit
from bot.keyboards import Btn
from bot.main import build_dispatcher
from bot.states import AdminStates


def _tg_msg(
    msg_id: int,
    uid: int,
    text: str | None = None,
    *,
    caption: str | None = None,
    entities: list[MessageEntity] | None = None,
    caption_entities: list[MessageEntity] | None = None,
    reply_to: Message | None = None,
    with_photo: bool = False,
) -> Message:
    photos = [PhotoSize(file_id="f1", file_unique_id="u1", width=100, height=100)] if with_photo else None
    return Message(
        message_id=msg_id,
        date=datetime.utcnow(),
        chat=Chat(id=uid, type="private"),
        from_user=TgUser(id=uid, is_bot=False, first_name="Admin", username="qubit_support"),
        text=text,
        caption=caption,
        entities=entities,
        caption_entities=caption_entities,
        reply_to_message=reply_to,
        photo=photos,
    )


def test_rich_text_preserves_formatting_and_escapes_plain_angle_brackets():
    plain_msg = _tg_msg(1, 100, "تحویل < 5 دقیقه & گارانتی کامل")
    assert _rich_text(plain_msg) == "تحویل &lt; 5 دقیقه &amp; گارانتی کامل"

    formatted_msg = _tg_msg(
        2,
        100,
        "پلن ویژه < 10$ با گارانتی",
        entities=[
            MessageEntity(type="bold", offset=0, length=8),
            MessageEntity(type="text_link", offset=18, length=7, url="https://example.com"),
        ],
    )
    rendered = _rich_text(formatted_msg)
    assert "<b>پلن ویژه</b>" in rendered
    assert "&lt; 10$" in rendered
    assert '<a href="https://example.com">گارانتی</a>' in rendered

    caption_msg = _tg_msg(
        3,
        100,
        None,
        caption="کپشن محصول <جدید>",
        caption_entities=[MessageEntity(type="bold", offset=0, length=10)],
        with_photo=True,
    )
    cap_rendered = _rich_text(caption_msg)
    assert "<b>کپشن محصول</b>" in cap_rendered
    assert "&lt;جدید&gt;" in cap_rendered


def test_split_chunks_stays_under_telegram_4096_limit():
    long_text = "\n".join([f"خط شماره {i} — توضیحات کامل محصول" for i in range(250)])
    assert len(long_text) > 5000
    parts = split_chunks(long_text)
    assert len(parts) >= 2
    assert all(len(part) <= 4096 for part in parts)
    assert "\n".join(parts) == long_text


async def test_admin_reply_in_prod_edit_is_not_swallowed_by_deliver_by_reply(monkeypatch):
    monkeypatch.setenv("ADMIN_IDS", "9001")
    get_settings.cache_clear()

    engine = make_engine("sqlite+aiosqlite:///:memory:")
    await create_all(engine)
    sm = make_sessionmaker(engine)

    async with sm() as s:
        cat = Category(title="AI")
        s.add(cat)
        await s.flush()
        prod = Product(
            category_id=cat.id,
            title="ChatGPT Plus",
            description="توضیحات قدیمی",
            guide="راهنمای طولانی " * 120,
            price=500_000,
        )
        s.add(prod)
        await s.commit()
        prod_id = prod.id

    dp = build_dispatcher(sm)
    bot = AsyncMock()
    bot.id = 999

    # Put admin in AdminStates.prod_edit (as prod_edit_start does)
    state = FSMContext(
        storage=dp.storage,
        key=StorageKey(bot_id=bot.id, chat_id=9001, user_id=9001),
    )
    await state.set_state(AdminStates.prod_edit)
    await state.update_data(prod_id=prod_id, field="description")

    prompt_msg = _tg_msg(10, 9001, "📄 توضیحات جدید (فارسی):")
    long_new_desc = ("توضیحات جدید فوق‌العاده < 5 دقیقه & تضمینی\n" * 85).strip()
    assert 3500 < len(long_new_desc) < 4050

    reply_msg = _tg_msg(11, 9001, long_new_desc, reply_to=prompt_msg)
    with patch.object(Message, "answer", new=AsyncMock()) as ans_mock:
        await dp.feed_update(bot, Update(update_id=1, message=reply_msg))
        assert ans_mock.await_count >= 1
        sent_text = ans_mock.await_args_list[0].args[0]
        assert "✅ ذخیره شد." in sent_text
        assert len(sent_text) <= 4096

    # Verify DB persisted the full new description and user product_text reflects it
    async with sm() as s:
        updated = await s.get(Product, prod_id)
        assert updated is not None
        assert "توضیحات قدیمی" not in updated.description
        assert "&lt; 5 دقیقه &amp; تضمینی" in updated.description
        # Admin preview stays safely under 4096 chars even with long description + long guide
        preview_text, _ = await _prod_view(s, prod_id)
        assert len(preview_text) < 3500

        user_card = product_text(updated, "fa", usdt_rate=0)
        assert "توضیحات جدید فوق‌العاده" in user_card

    # Also verify non-order reply when state is None falls through to user/admin menu handlers
    non_order_reply = _tg_msg(12, 9001, Btn.ADMIN, reply_to=prompt_msg)
    with patch.object(Message, "answer", new=AsyncMock()) as ans_mock2:
        await dp.feed_update(bot, Update(update_id=2, message=non_order_reply))
        assert ans_mock2.await_count == 1
        assert "پنل مدیریت" in ans_mock2.await_args.args[0]

    await engine.dispose()
    get_settings.cache_clear()


async def test_safe_edit_handles_long_card_and_unmodified_and_bad_entities():
    msg = AsyncMock()
    call = AsyncMock(spec=CallbackQuery)
    call.message = msg

    # 1. Long product card (> 4096 chars) splits cleanly across answer() calls
    huge_text = "خط توضیح\n" * 600
    await safe_edit(call, huge_text, kb=None)
    assert msg.edit_text.await_count == 0
    assert msg.answer.await_count >= 2

    # 2. "message is not modified" does NOT send a duplicate message
    msg.reset_mock()
    msg.edit_text.side_effect = TelegramBadRequest(
        method=SendMessage(chat_id=1, text="x"),
        message="Bad Request: message is not modified",
    )
    await safe_edit(call, "متن تکراری", kb=None)
    assert msg.answer.await_count == 0

    # 3. Malformed legacy HTML falls back to plain parse_mode=None instead of failing
    msg.reset_mock()
    msg.edit_text.side_effect = [
        TelegramBadRequest(
            method=SendMessage(chat_id=1, text="x"),
            message="Bad Request: can't parse entities: Unsupported start tag",
        ),
        None,
    ]
    await safe_edit(call, "متن با <unknown> تگ", kb=None)
    assert msg.edit_text.await_count == 2
    assert msg.edit_text.await_args_list[1].kwargs.get("parse_mode") is None
