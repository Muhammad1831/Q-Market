import asyncio

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import User
from bot.handlers.admin import AdmCb
from bot.keyboards import MENU_BUTTONS
from bot.states import AdminStates

router = Router(name="admin_broadcast")


@router.callback_query(AdmCb.filter((F.s == "bc") & (F.a == "start")))
async def bc_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.broadcast)
    await call.message.answer("📢 پیامی که می‌خواهید برای همه کاربران ارسال شود را بفرستید (متن، عکس، ویدیو و...):")
    await call.answer()


@router.message(AdminStates.broadcast, ~F.text.in_(MENU_BUTTONS))
async def bc_preview(message: Message, state: FSMContext):
    await state.set_state(AdminStates.broadcast_confirm)
    await state.update_data(from_chat=message.chat.id, msg_id=message.message_id)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ ارسال به همه", callback_data=AdmCb(s="bc", a="go").pack()),
                InlineKeyboardButton(text="🚫 لغو", callback_data=AdmCb(s="home").pack()),
            ]
        ]
    )
    await message.answer("آیا مطمئن هستید این پیام برای همه کاربران ارسال شود؟", reply_markup=kb)


@router.callback_query(AdmCb.filter((F.s == "bc") & (F.a == "go")))
async def bc_send(call: CallbackQuery, session: AsyncSession, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()
    if "msg_id" not in data:
        return await call.answer("پیامی ثبت نشده است.", show_alert=True)
    await call.answer("در حال ارسال...")
    await call.message.edit_text("⏳ ارسال پیام همگانی شروع شد...")

    uids = (await session.scalars(select(User.id).where(User.is_banned.is_(False), User.blocked_bot.is_(False)))).all()
    ok = fail = 0
    for uid in uids:
        try:
            await bot.copy_message(chat_id=uid, from_chat_id=data["from_chat"], message_id=data["msg_id"])
            ok += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 0.5)
            try:
                await bot.copy_message(chat_id=uid, from_chat_id=data["from_chat"], message_id=data["msg_id"])
                ok += 1
            except Exception:  # noqa: BLE001
                fail += 1
        except TelegramForbiddenError:
            u = await session.get(User, uid)
            if u:
                u.blocked_bot = True
            fail += 1
        except Exception:  # noqa: BLE001
            fail += 1
        await asyncio.sleep(0.05)  # ~20 msg/sec

    await call.message.answer(f"✅ ارسال همگانی تمام شد.\nموفق: <b>{ok}</b> | ناموفق: <b>{fail}</b>")
