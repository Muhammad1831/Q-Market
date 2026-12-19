from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from bot.db.base import create_all, make_engine, make_sessionmaker
from bot.db.models import (
    AdminMessage,
    Category,
    CommentStatus,
    Discount,
    Order,
    OrderStatus,
    Product,
    ProductAlert,
    ProductComment,
    Subscription,
    User,
)
from bot.handlers.admin import AdmCb
from bot.handlers.admin.catalog import (
    admin_comment_approve,
    admin_comment_delete,
    prod_notify_stock,
    prod_toggle,
)
from bot.handlers.admin.discounts import disc_uses
from bot.handlers.admin.receipts import deliver_by_reply, finish_processing_cb, start_processing_cb
from bot.handlers.user.shop import (
    _safe_author_name,
    product_kb,
    product_text,
    shop_cat,
    shop_comment_save,
    shop_comment_start,
    shop_comments,
    shop_prod,
    shop_stock_alert,
)
from bot.jobs import job_expiry_reminders
from bot.keyboards import ShopCb
from bot.services import notify, orders, settings
from bot.services.notify import ReviewCb


def _ikb_texts(markup) -> list[str]:
    return [btn.text for row in markup.inline_keyboard for btn in row]


# ------------------------------------------------------------------ 1. Discount code in receipt & history
async def test_discount_code_shown_on_receipt_even_after_discount_deleted_and_history_view(session, make_user, make_product):
    u = await make_user(301, cash=0)
    u.username = "buyer_one"
    p = await make_product(price=200_000)
    d = Discount(code="QUBIT50", kind="fixed", currency="TMN", value=50_000, used_count=0, is_active=True)
    session.add(d)
    await session.flush()

    o = await orders.create_draft(session, u, p, qty=1)
    o.discount_id, o.discount_code, o.discount_amount = d.id, d.code, 50_000
    await orders.pay(session, u, o, gift_allowed=True)
    await orders.submit_receipt(session, o, file_id="photo_1")
    await session.flush()

    # Check admin disc_uses history view before deletion
    call = AsyncMock()
    call.message = AsyncMock()
    await disc_uses(call, AdmCb(s="disc", a="uses", id=d.id), session)
    history_rendered = call.message.edit_text.await_args.args[0]
    assert "QUBIT50" in history_rendered
    assert f"#{o.id}" in history_rendered
    assert "@buyer_one" in history_rendered

    # Legacy order (created before discount_code column existed, only discount_id populated) resolves via FK lookup
    o_legacy = await orders.create_draft(session, u, p, qty=1)
    o_legacy.discount_id, o_legacy.discount_code, o_legacy.discount_amount = d.id, None, 50_000
    await session.flush()
    assert await notify.resolve_discount_code(session, o_legacy) == "QUBIT50"

    # Even after admin deletes the Discount row from DB, order_caption & resolve_discount_code still show QUBIT50!
    deleted_id = d.id
    await session.delete(d)
    await session.flush()
    assert await session.get(Discount, deleted_id) is None
    assert await notify.resolve_discount_code(session, o) == "QUBIT50"
    caption = notify.order_caption(o, u)
    assert "QUBIT50" in caption
    assert "50,000" in caption


# ------------------------------------------------------------------ 2. Configurable subscription expiry reminder
async def test_configurable_sub_reminder_days_and_disable():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    await create_all(engine)
    sm = make_sessionmaker(engine)
    bot = AsyncMock()
    now = datetime.utcnow()

    async with sm() as s:
        s.add(User(id=401, full_name="SubUser", lang="fa"))
        await s.flush()
        o = Order(user_id=401, product_id=1, product_title="ChatGPT", quantity=1, unit_price=100_000, status=OrderStatus.DELIVERED)
        s.add(o)
        await s.flush()
        sub_5d = Subscription(user_id=401, order_id=o.id, product_id=1, title="ChatGPT Plus", expires_at=now + timedelta(days=5))
        s.add(sub_5d)
        # 1) Set sub_reminder_days = 0 (disabled)
        await settings.set_(s, "sub_reminder_days", "0")
        await s.commit()
        sub_id = sub_5d.id

    await job_expiry_reminders(sm, bot)
    assert bot.send_message.await_count == 0

    # 2) Default 3 days should NOT trigger for a subscription expiring in 5 days
    async with sm() as s:
        await settings.set_(s, "sub_reminder_days", "3")
        await s.commit()
    await job_expiry_reminders(sm, bot)
    assert bot.send_message.await_count == 0

    # 3) Admin changes sub_reminder_days to 7 -> triggers reminder once with renew button
    async with sm() as s:
        await settings.set_(s, "sub_reminder_days", "7")
        await s.commit()
    await job_expiry_reminders(sm, bot)
    assert bot.send_message.await_count == 1
    sent_msg = bot.send_message.await_args.args[1]
    sent_kb = bot.send_message.await_args.kwargs["reply_markup"]
    assert "ChatGPT Plus" in sent_msg
    assert any("تمدید" in b for b in _ikb_texts(sent_kb))

    # Running job again must NOT send a duplicate reminder
    await job_expiry_reminders(sm, bot)
    assert bot.send_message.await_count == 1

    async with sm() as s:
        refreshed = await s.get(Subscription, sub_id)
        assert refreshed.reminded_3d is True

    await engine.dispose()


# ------------------------------------------------------------------ 3 & 4. Out-of-stock view + Back-in-stock notification
async def test_out_of_stock_product_visible_with_description_and_stock_alert_flow(session):
    cat = Category(title="هوش مصنوعی", is_active=True)
    session.add(cat)
    await session.flush()
    prod = Product(
        category_id=cat.id,
        title="Claude Pro",
        title_en="Claude Pro",
        description="توضیحات کامل محصول ناموجود",
        price=450_000,
        price_usd_cents=599,
        is_active=False,
    )
    u_fa = User(id=501, full_name="کاربر فارسی", lang="fa")
    u_en = User(id=502, full_name="English User", lang="en")
    session.add_all([prod, u_fa, u_en])
    await session.flush()

    # 1. Category listing shows inactive product with "ناموجود" badge instead of hiding it
    call = AsyncMock()
    call.message = AsyncMock()
    await shop_cat(call, ShopCb(a="cat", id=cat.id), session, u_fa)
    cat_kb = call.message.edit_text.await_args.kwargs["reply_markup"]
    assert any("ناموجود" in x for x in _ikb_texts(cat_kb))

    # 2. Tapping the inactive product opens full description & shows "🔔 موجود شد خبرم کن" instead of "🛒 ثبت سفارش"
    call.reset_mock()
    call.message = AsyncMock()
    state = AsyncMock()
    await shop_prod(call, ShopCb(a="prod", id=prod.id), session, u_fa, state)
    prod_body = call.message.edit_text.await_args.args[0]
    prod_markup = call.message.edit_text.await_args.kwargs["reply_markup"]
    assert "توضیحات کامل محصول ناموجود" in prod_body
    assert "ناموجود" in prod_body
    btns = _ikb_texts(prod_markup)
    assert any("خبرم کن" in b for b in btns)
    assert not any("ثبت سفارش" in b for b in btns)

    # 3. Both FA and EN users subscribe to back-in-stock alert
    call_alrt = AsyncMock()
    call_alrt.message = AsyncMock()
    await shop_stock_alert(call_alrt, ShopCb(a="alrt", id=prod.id), session, u_fa)
    await shop_stock_alert(call_alrt, ShopCb(a="alrt", id=prod.id), session, u_en)
    alerts = (await session.scalars(select(ProductAlert).where(ProductAlert.product_id == prod.id))).all()
    assert len(alerts) == 2

    # 4. Admin toggles product active -> does NOT auto-spam yet, shows "📣 اطلاع‌رسانی موجود شدن (2 نفر)" button
    bot = AsyncMock()
    adm_call = AsyncMock()
    adm_call.message = AsyncMock()
    await prod_toggle(adm_call, AdmCb(s="prod", a="tact", id=prod.id), session)
    assert prod.is_active is True
    assert bot.send_message.await_count == 0
    adm_kb = adm_call.message.edit_text.await_args.kwargs["reply_markup"]
    assert any("اطلاع‌رسانی موجود شدن (2 نفر)" in b for b in _ikb_texts(adm_kb))

    # 5. Admin clicks "📣 اطلاع‌رسانی موجود شدن" -> notifies both users in their own language & clears alerts
    with patch("asyncio.sleep", new=AsyncMock()):
        await prod_notify_stock(adm_call, AdmCb(s="prod", a="notify", id=prod.id), session, bot)
    assert bot.send_message.await_count == 2
    sent_texts = [c.args[1] for c in bot.send_message.await_args_list]
    assert any("دوباره موجود شد" in txt for txt in sent_texts)
    assert any("back in stock" in txt for txt in sent_texts)
    remaining_alerts = (await session.scalars(select(ProductAlert).where(ProductAlert.product_id == prod.id))).all()
    assert remaining_alerts == []


# ------------------------------------------------------------------ 5. Verified buyer comments + admin moderation
async def test_product_comments_only_buyers_moderation_privacy_and_deletion(session):
    cat = Category(title="AI", is_active=True)
    session.add(cat)
    await session.flush()
    prod = Product(category_id=cat.id, title="Gemini Pro", price=300_000, is_active=True)
    non_buyer = User(id=601, full_name="رهگذر", username="visitor_id", lang="fa")
    buyer = User(id=602, full_name="علی رضایی @ali_secret", username="ali_private", lang="fa")
    session.add_all([prod, non_buyer, buyer])
    await session.flush()

    # Privacy check: author_name strips @mentions and last name, never leaks username
    assert _safe_author_name(buyer) == "علی"

    # 1. Non-buyer cannot start writing a comment
    call = AsyncMock()
    call.message = AsyncMock()
    state = AsyncMock()
    await shop_comment_start(call, ShopCb(a="cadd", id=prod.id), session, non_buyer, state)
    assert state.set_state.await_count == 0
    assert "فقط خریدارانی" in call.answer.await_args.args[0]

    # 2. Buyer gets a DELIVERED order -> allowed to submit 1 comment
    delivered_order = Order(
        user_id=buyer.id,
        product_id=prod.id,
        product_title=prod.title,
        quantity=1,
        unit_price=300_000,
        status=OrderStatus.DELIVERED,
    )
    session.add(delivered_order)
    await session.flush()

    state_data = {"product_id": prod.id}
    buyer_state = AsyncMock()
    buyer_state.get_data = AsyncMock(return_value=state_data)
    msg = AsyncMock()
    msg.text = "اکانت بسیار سریع و عالی تحویل داده شد!"
    bot = AsyncMock()
    await shop_comment_save(msg, session, buyer, buyer_state, bot)

    cmt = await session.scalar(select(ProductComment).where(ProductComment.product_id == prod.id))
    assert cmt is not None
    assert cmt.status == CommentStatus.PENDING
    assert cmt.author_name == "علی"
    assert "ali_private" not in cmt.author_name

    # Duplicate comment by same buyer on same product is blocked
    call2 = AsyncMock()
    call2.message = AsyncMock()
    await shop_comment_start(call2, ShopCb(a="cadd", id=prod.id), session, buyer, buyer_state)
    assert "قبلاً" in call2.answer.await_args.args[0]

    # Pending comment is NOT publicly shown to other users yet
    view_call = AsyncMock()
    view_call.message = AsyncMock()
    await shop_comments(view_call, ShopCb(a="cmts", id=prod.id, n=0), session, non_buyer, AsyncMock())
    assert "اکانت بسیار سریع" not in view_call.message.edit_text.await_args.args[0]

    # 3. Admin approves the comment -> visible publicly + buyer notified
    adm_call = AsyncMock()
    adm_call.message = AsyncMock()
    adm_call.message.html_text = "نظر جدید"
    await admin_comment_approve(adm_call, AdmCb(s="cmt", a="ok", id=cmt.id, extra="notif"), session, bot)
    assert cmt.status == CommentStatus.APPROVED
    assert bot.send_message.await_count == 1  # buyer notified of approval

    view_call.reset_mock()
    view_call.message = AsyncMock()
    await shop_comments(view_call, ShopCb(a="cmts", id=prod.id, n=0), session, non_buyer, AsyncMock())
    public_view = view_call.message.edit_text.await_args.args[0]
    assert "اکانت بسیار سریع و عالی تحویل داده شد!" in public_view
    assert "علی" in public_view
    assert "ali_private" not in public_view

    # 4. Admin deletes the published comment -> removed from DB
    await admin_comment_delete(adm_call, AdmCb(s="cmt", a="del", id=cmt.id, extra=f"list_{prod.id}_0"), session)
    assert await session.get(ProductComment, cmt.id) is None


# ------------------------------------------------------------------ 6. 3-Step order processing + fail & wallet refund
async def test_three_step_processing_enforced_before_reply_delivery_and_fail_refund(session, make_user, make_product):
    u = await make_user(701, cash=50_000, gift=30_000)
    p = await make_product(price=200_000, days=30, gift_allowed=True)

    # Mixed payment order: 30k gift + 50k cash + 120k card receipt
    o = await orders.create_draft(session, u, p, qty=1)
    await orders.pay(session, u, o, gift_allowed=True)
    await orders.submit_receipt(session, o, file_id="receipt_img")
    await orders.approve(session, o)
    assert o.status == OrderStatus.AWAITING_DELIVERY
    assert u.cash_balance == 0 and u.gift_balance == 0

    am = AdminMessage(chat_id=9001, message_id=50, kind="order", ref_id=o.id)
    session.add(am)
    await session.flush()

    bot = AsyncMock()
    reply_msg = AsyncMock()
    reply_msg.chat.id = 9001
    reply_msg.message_id = 88
    reply_msg.reply_to_message.message_id = 50

    # 1. Replying BEFORE clicking "⚙️ در حال پردازش" is rejected
    await deliver_by_reply(reply_msg, session, bot)
    assert o.status == OrderStatus.AWAITING_DELIVERY
    assert "ابتدا روی دکمه" in reply_msg.reply.await_args.args[0]

    # 2. Admin clicks "⚙️ انتقال به در حال پردازش" -> status=PROCESSING & buyer notified
    proc_call = AsyncMock()
    await start_processing_cb(proc_call, ReviewCb(kind="order", a="proc", id=o.id), session, bot)
    assert o.status == OrderStatus.PROCESSING
    assert bot.send_message.await_count == 1
    assert "در حال پردازش" in bot.send_message.await_args.args[1]

    # Replying while still in PROCESSING (before "✅ اتمام پردازش") is ALSO blocked
    reply_msg.reply.reset_mock()
    await deliver_by_reply(reply_msg, session, bot)
    assert o.status == OrderStatus.PROCESSING
    assert "اتمام پردازش" in reply_msg.reply.await_args.args[0]

    # 3. Admin clicks "✅ اتمام پردازش" -> status=READY_TO_DELIVER -> reply now delivers!
    done_call = AsyncMock()
    await finish_processing_cb(done_call, ReviewCb(kind="order", a="done", id=o.id), session, bot)
    assert o.status == OrderStatus.READY_TO_DELIVER

    reply_msg.reply.reset_mock()
    await deliver_by_reply(reply_msg, session, bot)
    assert o.status == OrderStatus.DELIVERED
    assert bot.copy_message.await_count == 1

    # 4. Failure path on a second paid card+wallet order refunds FULL amount (gift -> gift, cash + card_due -> cash)
    u2 = await make_user(702, cash=40_000, gift=20_000)
    o2 = await orders.create_draft(session, u2, p, qty=1)
    await orders.pay(session, u2, o2, gift_allowed=True)  # 20k gift + 40k cash + 140k card_due
    await orders.submit_receipt(session, o2, file_id="receipt_img_2")
    await orders.approve(session, o2)
    await orders.start_processing(session, o2)

    refunded_total = await orders.fail_and_refund_to_wallet(session, o2, "اکانت واجد شرایط نبود")
    assert refunded_total == 200_000
    assert o2.status == OrderStatus.CANCELLED
    assert u2.gift_balance == 20_000
    assert u2.cash_balance == 180_000  # 40k wallet cash + 140k approved card payment credited to wallet!
