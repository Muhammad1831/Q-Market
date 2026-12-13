from datetime import datetime, timedelta

import pytest

from bot.db.models import Category, Discount, FAQ, OrderStatus, Product, User
from bot.handlers.user.shop import product_text
from bot.i18n import BTN_LANGUAGE
from bot.keyboards import join_kb, main_menu
from bot.services import discounts, notify, orders, rates, referral, topups, wallet
from bot.utils import fmt_cents, fmt_remaining, parse_usd_cents


def _kb_texts(markup) -> list[str]:
    return [btn.text for row in markup.keyboard for btn in row]


def _ikb_texts(markup) -> list[str]:
    return [btn.text for row in markup.inline_keyboard for btn in row]


def test_language_button_constant_in_both_menus_and_join_gate():
    fa_btns = _kb_texts(main_menu(is_admin=False, lang="fa"))
    en_btns = _kb_texts(main_menu(is_admin=False, lang="en"))
    assert BTN_LANGUAGE == "🌐 Language"
    assert "🌐 Language" in fa_btns
    assert "🌐 Language" in en_btns
    assert "🛍 فروشگاه" in fa_btns and "🛍 Shop" in en_btns

    assert any("English" in x for x in _ikb_texts(join_kb("fa")))
    assert any("فارسی" in x for x in _ikb_texts(join_kb("en")))


def test_content_translation_and_persian_fallback():
    c = Category(title="هوش مصنوعی", title_en="")
    assert c.t_title("en") == "هوش مصنوعی"
    c.title_en = "AI Tools"
    assert c.t_title("en") == "AI Tools"
    assert c.t_title("fa") == "هوش مصنوعی"

    p = Product(
        category_id=1,
        title="چت‌جی‌پی‌تی",
        title_en="ChatGPT Plus",
        description="توضیح فارسی",
        price=500_000,
        price_usd_cents=499,
        duration_days=30,
        input_prompt="ایمیل | رمز",
        input_prompt_en="Email | Password",
    )
    assert p.t_title("en") == "ChatGPT Plus"
    assert p.t_description("en") == "توضیح فارسی"  # fallback when description_en empty
    assert p.t_input_prompt("en") == "Email | Password"

    en_card = product_text(p, "en", usdt_rate=100_000)
    assert "$4.99" in en_card
    assert "تومان" not in en_card and "Toman" not in en_card

    f = FAQ(question="سوال؟", answer="پاسخ", question_en="Question?", answer_en="")
    assert f.t_question("en") == "Question?"
    assert f.t_answer("en") == "پاسخ"


async def test_usd_pricing_explicit_and_auto_conversion(session):
    c = Category(title="AI", title_en="AI")
    session.add(c)
    await session.flush()

    explicit = Product(category_id=c.id, title="P1", price=500_000, price_usd_cents=499)
    auto = Product(category_id=c.id, title="P2", price=150_000, price_usd_cents=None)
    session.add_all([explicit, auto])
    await session.flush()

    assert orders.resolve_product_unit_price(explicit, "USD", usdt_rate=0) == 499
    assert orders.resolve_product_unit_price(auto, "USD", usdt_rate=100_000) == 150
    assert orders.resolve_product_unit_price(auto, "USD", usdt_rate=0) is None

    en_user = User(id=201, full_name="John", lang="en")
    session.add(en_user)
    await session.flush()

    with pytest.raises(orders.PriceUnavailableError):
        await orders.create_draft(session, en_user, auto, qty=1, usdt_rate=0)


async def test_usd_order_mixed_payment_txid_and_reject_refund(session):
    c = Category(title="AI")
    session.add(c)
    await session.flush()
    p = Product(category_id=c.id, title="جمینای", title_en="Gemini Pro", price=500_000, price_usd_cents=499, gift_allowed=True)
    u = User(
        id=202,
        full_name="Alice",
        lang="en",
        cash_balance=99_000,  # Toman wallet must stay untouched
        usd_cash_cents=200,
        usd_gift_cents=100,
    )
    session.add_all([p, u])
    await session.flush()

    o = await orders.create_draft(session, u, p, qty=1)
    assert o.currency == "USD"
    assert o.product_title == "Gemini Pro"
    assert o.unit_price == 499

    await orders.pay(session, u, o, gift_allowed=True)
    assert o.status == OrderStatus.AWAITING_RECEIPT
    assert (o.paid_gift, o.paid_cash, o.card_due) == (100, 200, 199)
    assert u.usd_cash_cents == 0 and u.usd_gift_cents == 0
    assert u.cash_balance == 99_000

    await orders.submit_receipt(session, o, file_id=None, receipt_text="0x9988776655aabbcc")
    assert o.status == OrderStatus.AWAITING_APPROVAL
    cap = notify.order_caption(o, u)
    assert "🇬🇧 EN" in cap and "USDT" in cap and "$1.99" in cap and "0x9988776655aabbcc" in cap

    await orders.reject(session, o, "Invalid TxID")
    assert o.status == OrderStatus.REJECTED
    assert u.usd_cash_cents == 200 and u.usd_gift_cents == 100
    assert u.cash_balance == 99_000


async def test_usd_topup_and_currency_discounts(session):
    u = User(id=203, full_name="Bob", lang="en")
    c = Category(title="AI")
    session.add_all([u, c])
    await session.flush()
    p = Product(category_id=c.id, title="GPT", price=500_000, price_usd_cents=1000)
    session.add(p)
    await session.flush()

    await rates.save_rate(session, 90_000, "manual")
    t_row = await topups.create(session, u, amount=1000, currency="USD")
    await topups.submit_receipt(session, t_row, receipt_text="TX_TOPUP_10USD")
    await topups.approve(session, t_row)

    # Rate fluctuation must NOT alter USD balance
    await rates.save_rate(session, 120_000, "manual")
    assert u.usd_cash_cents == 1000
    assert fmt_cents(u.usd_cash_cents) == "$10.00"

    d_usd = Discount(code="USD2", kind="fixed", currency="USD", value=200, is_active=True)
    d_tmn = Discount(code="TMN50", kind="fixed", currency="TMN", value=50_000, is_active=True)
    d_pct = Discount(code="ALL10", kind="percent", currency="TMN", value=10, is_active=True)
    session.add_all([d_usd, d_tmn, d_pct])
    await session.flush()

    found, amt, err = await discounts.validate(session, "USD2", p.id, 1000, currency="USD", lang="en")
    assert found and amt == 200 and err == ""

    found, amt, err = await discounts.validate(session, "TMN50", p.id, 1000, currency="USD", lang="en")
    assert found is None and "USD" in err

    found, amt, err = await discounts.validate(session, "ALL10", p.id, 1000, currency="USD", lang="en")
    assert found and amt == 100


async def test_english_referral_reward_spend_and_clawback(session):
    inviter = User(id=301, full_name="InviterEN", lang="en")
    invitee = User(id=302, full_name="Invitee")
    session.add_all([inviter, invitee])
    await session.flush()

    assert await referral.register(session, invitee, inviter.id)
    res = await referral.on_verified(session, invitee)
    assert res and res.currency == "USD" and res.amount == 30
    assert inviter.usd_gift_cents == 30 and inviter.gift_balance == 0

    await wallet.spend_gift(session, inviter, 10, "order:99", currency="USD")
    assert inviter.usd_gift_cents == 20

    rev = await referral.revoke(session, invitee.id)
    assert rev and rev.currency == "USD" and rev.amount == 20
    assert inviter.usd_gift_cents == 0

    st = await referral.stats(session, inviter.id)
    assert st.earned_usd_cents == 10 and st.earned == 0


def test_usd_parser_and_english_remaining_time():
    assert parse_usd_cents("$4.99") == 499
    assert parse_usd_cents("۱۲.۵") == 1250
    assert parse_usd_cents("-2.5", allow_negative=False) is None
    assert parse_usd_cents("-2.5", allow_negative=True) == -250
    assert fmt_cents(499) == "$4.99"

    now = datetime(2026, 1, 1)
    assert "5d 3h remaining" in fmt_remaining(now + timedelta(days=5, hours=3, minutes=1), now, lang="en")
    assert "Expired" in fmt_remaining(now - timedelta(seconds=1), now, lang="en")
    assert "Lifetime" in fmt_remaining(None, now, lang="en")
