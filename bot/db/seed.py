"""Default editable settings and texts. Admin can change all of these from the bot."""

DEFAULTS: dict[str, str] = {
    # --- texts (HTML allowed) ---
    "welcome_text": "سلام {name} 👋\nبه فروشگاه <b>Qubit</b> خوش آمدی!\nاز منوی زیر یکی از گزینه‌ها را انتخاب کن.",
    "join_text": "🔒 برای استفاده از ربات ابتدا باید در کانال ما عضو شوی.\nبعد از عضویت روی «✅ بررسی عضویت» بزن.",
    "shop_text": "🛍 دسته‌بندی مورد نظرت را انتخاب کن:",
    "support_text": "📞 برای ارتباط با پشتیبانی پیام بده.\nساعات پاسخگویی: ۱۰ صبح تا ۱۲ شب",
    "guide_text": "📖 <b>راهنمای خرید</b>\n\n۱. از «فروشگاه» محصول را انتخاب کن.\n۲. تعداد را وارد کن و فاکتور را ببین.\n۳. پرداخت را انجام بده و عکس فیش را بفرست.\n۴. بعد از تایید، اطلاعات اکانت برایت ارسال می‌شود.",
    "faq_text": "❓ دسته‌بندی مورد نظرت را انتخاب کن:",
    "referral_text": "🎁 <b>معرفی دوستان</b>\n\nبا لینک اختصاصی خودت دوستانت را دعوت کن. به ازای هر دعوت موفق (ورود با لینک و عضویت در کانال) مبلغ {reward} تومان موجودی هدیه می‌گیری.\nحداکثر {cap} دعوت موفق قابل قبول است.\n⚠️ موجودی هدیه فقط برای برخی محصولات قابل استفاده است و اگر دوستت قبل از مصرف هدیه از ربات یا کانال خارج شود، از حسابت کسر می‌شود.",
    "payment_text": "💳 لطفاً مبلغ <b>{amount}</b> تومان را به کارت زیر واریز کن:\n\n<code>{card_number}</code>\nبه نام: {card_holder}\n\nبعد از واریز، <b>عکس فیش</b> را همین‌جا ارسال کن.",
    "wallet_text": "👛 <b>کیف پول</b>",
    # --- payment / business settings ---
    "card_number": "6037-0000-0000-0000",
    "card_holder": "نام صاحب حساب",
    "min_topup": "50000",
    "referral_reward": "30000",
    "referral_cap": "10",
    "order_expire_hours": "24",
    # --- dollar rate cache ---
    "usdt_rate": "0",
    "usdt_rate_updated_at": "",
    "usdt_rate_source": "",
}

# keys shown in the admin "texts & settings" editor, with Persian labels
EDITABLE: dict[str, str] = {
    "welcome_text": "متن خوش‌آمد ({name})",
    "join_text": "متن عضویت اجباری",
    "shop_text": "متن فروشگاه",
    "support_text": "متن پشتیبانی",
    "guide_text": "متن راهنما",
    "faq_text": "متن سوالات متداول",
    "referral_text": "متن معرفی دوستان ({reward} {cap})",
    "payment_text": "متن پرداخت ({amount} {card_number} {card_holder})",
    "wallet_text": "متن کیف پول",
    "card_number": "شماره کارت",
    "card_holder": "نام صاحب حساب",
    "min_topup": "حداقل افزایش موجودی (تومان)",
    "referral_reward": "پاداش هر دعوت (تومان)",
    "referral_cap": "سقف دعوت موفق",
    "order_expire_hours": "مهلت ارسال فیش (ساعت)",
}

NUMERIC_KEYS = {"min_topup", "referral_reward", "referral_cap", "order_expire_hours"}
