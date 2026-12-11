import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import FAQ, Category
from bot.keyboards import Btn, FaqCb
from bot.services import settings

router = Router(name="user_faq")


async def _faq_cats_view(session: AsyncSession) -> tuple[str, InlineKeyboardMarkup]:
    cats = (await session.scalars(select(Category).where(Category.is_active).order_by(Category.sort_order, Category.id))).all()
    b = InlineKeyboardBuilder()
    for c in cats:
        b.button(text=c.title, callback_data=FaqCb(a="cat", id=c.id))
    b.adjust(2)
    text = await settings.get(session, "faq_text")
    if not cats:
        text += "\n\n(هنوز دسته‌بندی ثبت نشده است)"
    return text, b.as_markup()


@router.message(F.text == Btn.FAQ)
async def faq_menu(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await _faq_cats_view(session)
    await message.answer(text, reply_markup=kb)


@router.callback_query(FaqCb.filter(F.a == "cats"))
async def faq_cats(call: CallbackQuery, session: AsyncSession):
    text, kb = await _faq_cats_view(session)
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:  # noqa: BLE001
        await call.message.answer(text, reply_markup=kb)
    await call.answer()


@router.callback_query(FaqCb.filter(F.a == "cat"))
async def faq_list(call: CallbackQuery, callback_data: FaqCb, session: AsyncSession):
    cat = await session.get(Category, callback_data.id)
    if not cat:
        return await call.answer("دسته پیدا نشد.", show_alert=True)
    faqs = (await session.scalars(select(FAQ).where(FAQ.category_id == cat.id).order_by(FAQ.id))).all()
    b = InlineKeyboardBuilder()
    for f in faqs:
        b.button(text=f.question[:60], callback_data=FaqCb(a="q", id=f.id))
    b.button(text="🔙 بازگشت", callback_data=FaqCb(a="cats"))
    b.adjust(1)
    text = f"❓ <b>سوالات متداول — {html.escape(cat.title)}</b>"
    if not faqs:
        text += "\n\nسوالی برای این دسته ثبت نشده است."
    try:
        await call.message.edit_text(text, reply_markup=b.as_markup())
    except Exception:  # noqa: BLE001
        await call.message.answer(text, reply_markup=b.as_markup())
    await call.answer()


@router.callback_query(FaqCb.filter(F.a == "q"))
async def faq_answer(call: CallbackQuery, callback_data: FaqCb, session: AsyncSession):
    f = await session.get(FAQ, callback_data.id)
    if not f:
        return await call.answer("سوال پیدا نشد.", show_alert=True)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🔙 بازگشت", callback_data=FaqCb(a="cat", id=f.category_id or 0).pack())]]
    )
    text = f"❓ <b>{html.escape(f.question)}</b>\n\n{f.answer}"
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:  # noqa: BLE001
        await call.message.answer(text, reply_markup=kb)
    await call.answer()
