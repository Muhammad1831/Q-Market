"""Default editable settings and texts (Persian & English). Admin can change all of these from the bot."""

DEFAULTS: dict[str, str] = {
    # --- Persian texts (HTML allowed) ---
    "welcome_text": "سلام {name} 👋\nبه فروشگاه <b>Qubit</b> خوش آمدی!\nاز منوی زیر یکی از گزینه‌ها را انتخاب کن.",
    "join_text": "🔒 برای استفاده از ربات ابتدا باید در کانال ما عضو شوی.\nبعد از عضویت روی «✅ بررسی عضویت» بزن.",
    "shop_text": "🛍 دسته‌بندی مورد نظرت را انتخاب کن:",
    "support_text": "📞 برای ارتباط با پشتیبانی پیام بده.\nساعات پاسخگویی: ۱۰ صبح تا ۱۲ شب",
    "guide_text": "📖 <b>راهنمای خرید</b>\n\n۱. از «فروشگاه» محصول را انتخاب کن.\n۲. تعداد را وارد کن و فاکتور را ببین.\n۳. پرداخت را انجام بده و عکس فیش را بفرست.\n۴. بعد از تایید، اطلاعات اکانت برایت ارسال می‌شود.",
    "faq_text": "❓ دسته‌بندی مورد نظرت را انتخاب کن:",
    "referral_text": "🎁 <b>معرفی دوستان</b>\n\nبا لینک اختصاصی خودت دوستانت را دعوت کن. به ازای هر دعوت موفق (ورود با لینک و عضویت در کانال) مبلغ {reward} تومان موجودی هدیه می‌گیری.\nحداکثر {cap} دعوت موفق قابل قبول است.\n⚠️ موجودی هدیه فقط برای برخی محصولات قابل استفاده است و اگر دوستت قبل از مصرف هدیه از ربات یا کانال خارج شود، از حسابت کسر می‌شود.",
    "payment_text": "💳 لطفاً مبلغ <b>{amount}</b> تومان را به کارت زیر واریز کن:\n\n<code>{card_number}</code>\nبه نام: {card_holder}\n\nبعد از واریز، <b>عکس فیش</b> را همین‌جا ارسال کن.",
    "wallet_text": "👛 <b>کیف پول</b>",

    # --- English texts (HTML allowed) ---
    "welcome_text_en": "Hello {name} 👋\nWelcome to <b>Qubit</b> AI Store!\nChoose an option from the menu below.",
    "join_text_en": "🔒 To use this bot, please join our official channel first.\nThen tap \"✅ Verify Membership\".",
    "shop_text_en": "🛍 Choose a category:",
    "support_text_en": "📞 Need help? Message our support team.\nSupport hours: 10:00 – 24:00 (UTC+3:30)",
    "guide_text_en": "📖 <b>How to Order</b>\n\n1. Open \"Shop\" and select a product.\n2. Choose quantity and review your invoice.\n3. Send the USDT payment and submit a screenshot or TxID.\n4. Once verified, your account will be delivered right here.",
    "faq_text_en": "❓ Select a category to view frequently asked questions:",
    "referral_text_en": "🎁 <b>Invite Friends</b>\n\nShare your personal referral link. For every friend who joins the bot and verifies channel membership, you earn <b>{reward}</b> in gift balance (up to {cap} friends).\n⚠️ Gift balance is valid on eligible products only, and unspent gift rewards are revoked if an invited friend leaves the channel or blocks the bot.",
    "usdt_payment_text_en": "💳 Please send exactly <b>{amount} USDT</b> via <b>{usdt_network}</b> network to:\n\n<code>{usdt_address}</code>\n\nAfter sending, reply here with a <b>payment screenshot</b> or paste your <b>transaction hash (TxID)</b>.",
    "wallet_text_en": "👛 <b>My Wallet (USD)</b>",

    # --- Toman payment / business settings ---
    "card_number": "6037-0000-0000-0000",
    "card_holder": "نام صاحب حساب",
    "min_topup": "50000",
    "referral_reward": "30000",

    # --- USD (USDT) payment / business settings ---
    "usdt_address": "TYourTRC20WalletAddressHere",
    "usdt_network": "TRC20",
    "min_topup_usd": "1.00",
    "referral_reward_usd": "0.30",

    # --- shared settings ---
    "referral_cap": "10",
    "referral_min_invites": "0",
    "order_expire_hours": "24",
    "sub_reminder_days": "3",

    # --- dollar rate cache ---
    "usdt_rate": "0",
    "usdt_rate_updated_at": "",
    "usdt_rate_source": "",
}

EDITABLE_GROUPS: dict[str, dict[str, str]] = {
    "fa": {
        "welcome_text": "متن خوش‌آمد فارسی ({name})",
        "join_text": "متن عضویت اجباری فارسی",
        "shop_text": "متن فروشگاه فارسی",
        "support_text": "متن پشتیبانی فارسی",
        "guide_text": "متن راهنما فارسی",
        "faq_text": "متن سوالات متداول فارسی",
        "referral_text": "متن معرفی دوستان فارسی ({reward} {cap})",
        "payment_text": "متن پرداخت تومانی ({amount} {card_number} {card_holder})",
        "wallet_text": "متن کیف پول فارسی",
        "card_number": "شماره کارت",
        "card_holder": "نام صاحب حساب",
        "min_topup": "حداقل شارژ تومانی (تومان)",
    },
    "en": {
        "welcome_text_en": "متن خوش‌آمد انگلیسی ({name})",
        "join_text_en": "متن عضویت اجباری انگلیسی",
        "shop_text_en": "متن فروشگاه انگلیسی",
        "support_text_en": "متن پشتیبانی انگلیسی",
        "guide_text_en": "متن راهنما انگلیسی",
        "faq_text_en": "متن FAQ انگلیسی",
        "referral_text_en": "متن دعوت انگلیسی ({reward} {cap})",
        "usdt_payment_text_en": "متن پرداخت تتر ({amount} {usdt_address} {usdt_network})",
        "wallet_text_en": "متن کیف پول انگلیسی",
        "usdt_address": "آدرس ولت USDT",
        "usdt_network": "شبکه USDT (مثلاً TRC20 / TON)",
        "min_topup_usd": "حداقل شارژ دلاری ($ مثلاً 1.00)",
    },
    "general": {
        "referral_reward": "پاداش دعوت فارسی (تومان)",
        "referral_reward_usd": "پاداش دعوت انگلیسی ($ مثلاً 0.30)",
        "referral_cap": "سقف دعوت موفق",
        "referral_min_invites": "حداقل دعوت موفق برای مصرف هدیه (0 = بدون شرط)",
        "order_expire_hours": "مهلت ارسال فیش/رسید (ساعت)",
        "sub_reminder_days": "یادآوری انقضای اشتراک (چند روز مانده؛ 0 = غیرفعال)",
    },
}

EDITABLE: dict[str, str] = {k: v for grp in EDITABLE_GROUPS.values() for k, v in grp.items()}

NUMERIC_KEYS = {
    "min_topup",
    "referral_reward",
    "referral_cap",
    "referral_min_invites",
    "order_expire_hours",
    "sub_reminder_days",
}
USD_KEYS = {"min_topup_usd", "referral_reward_usd"}
