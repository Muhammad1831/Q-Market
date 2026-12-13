import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import FAQ, Category, User
from bot.i18n import t
from bot.keyboards import FAQ_BTNS, FaqCb
from bot.services import settings

router = Router(name="user_faq")


async def _faq_cats_view(session: AsyncSession, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    cats = (await session.scalars(select(Category).where(Category.is_active).order_by(Category.sort_order, Category.id))).all()
    b = InlineKeyboardBuilder()
    for c in cats:
        b.button(text=c.t_title(lang), callback_data=FaqCb(a="cat", id=c.id))
    b.adjust(2)
    text = await settings.get_localized(session, "faq_text", lang)
    if not cats:
        text += "\n\n" + t("faq_no_cats", lang)
    return text, b.as_markup()


@router.message(F.text.in_(FAQ_BTNS))
async def faq_menu(message: Message, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    text, kb = await _faq_cats_view(session, user.lang)
    await message.answer(text, reply_markup=kb)


@router.callback_query(FaqCb.filter(F.a == "cats"))
async def faq_cats(call: CallbackQuery, session: AsyncSession, user: User):
    text, kb = await _faq_cats_view(session, user.lang)
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:  # noqa: BLE001
        await call.message.answer(text, reply_markup=kb)
    await call.answer()


@router.callback_query(FaqCb.filter(F.a == "cat"))
async def faq_list(call: CallbackQuery, callback_data: FaqCb, session: AsyncSession, user: User):
    cat = await session.get(Category, callback_data.id)
    if not cat:
        return await call.answer(t("cat_unavailable", user.lang), show_alert=True)
    faqs = (await session.scalars(select(FAQ).where(FAQ.category_id == cat.id).order_by(FAQ.id))).all()
    b = InlineKeyboardBuilder()
    for f in faqs:
        b.button(text=f.t_question(user.lang)[:60], callback_data=FaqCb(a="q", id=f.id))
    b.button(text=t("back_btn", user.lang), callback_data=FaqCb(a="cats"))
    b.adjust(1)
    text = t("faq_cat_header", user.lang, title=html.escape(cat.t_title(user.lang)))
    if not faqs:
        text += "\n\n" + t("no_faq", user.lang)
    try:
        await call.message.edit_text(text, reply_markup=b.as_markup())
    except Exception:  # noqa: BLE001
        await call.message.answer(text, reply_markup=b.as_markup())
    await call.answer()


@router.callback_query(FaqCb.filter(F.a == "q"))
async def faq_answer(call: CallbackQuery, callback_data: FaqCb, session: AsyncSession, user: User):
    f = await session.get(FAQ, callback_data.id)
    if not f:
        return await call.answer(t("no_faq", user.lang), show_alert=True)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t("back_btn", user.lang), callback_data=FaqCb(a="cat", id=f.category_id or 0).pack())]]
    )
    text = f"❓ <b>{html.escape(f.t_question(user.lang))}</b>\n\n{f.t_answer(user.lang)}"
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:  # noqa: BLE001
        await call.message.answer(text, reply_markup=kb)
    await call.answer()
