"""Bilingual (Persian 'fa' / English 'en') UI strings and button constants."""

from bot.utils import render

BTN_LANGUAGE = "🌐 Language"


class MenuLabels:
    SHOP = {"fa": "🛍 فروشگاه", "en": "🛍 Shop"}
    SUBS = {"fa": "📦 اشتراک‌های من", "en": "📦 My Subscriptions"}
    WALLET = {"fa": "👛 کیف پول", "en": "👛 Wallet"}
    REFERRAL = {"fa": "🎁 معرفی دوستان", "en": "🎁 Invite Friends"}
    SUPPORT = {"fa": "📞 پشتیبانی", "en": "📞 Support"}
    GUIDE = {"fa": "📖 راهنما", "en": "📖 Guide"}
    FAQ = {"fa": "❓ سوالات متداول", "en": "❓ FAQ"}
    ADMIN = "⚙️ پنل مدیریت"


def menu_set(mapping: dict[str, str]) -> set[str]:
    return set(mapping.values())


STRINGS: dict[str, dict[str, str]] = {
    # --- common / auth / language ---
    "banned": {
        "fa": "⛔️ دسترسی شما به ربات مسدود شده است.",
        "en": "⛔️ Your access to this bot has been suspended.",
    },
    "join_channel_btn": {"fa": "📢 عضویت در کانال", "en": "📢 Join Channel"},
    "check_join_btn": {"fa": "✅ بررسی عضویت", "en": "✅ Verify Membership"},
    "switch_lang_btn": {"fa": "🌐 English", "en": "🌐 فارسی"},
    "join_first_alert": {"fa": "ابتدا در کانال عضو شوید.", "en": "Please join our channel first."},
    "join_ok_toast": {"fa": "✅ عضویت شما تایید شد.", "en": "✅ Membership verified!"},
    "join_fail_alert": {"fa": "❌ هنوز در کانال عضو نشده‌اید.", "en": "❌ You haven't joined the channel yet."},
    "lang_prompt": {
        "fa": "🌐 زبان مورد نظر خود را انتخاب کنید:\nPlease choose your preferred language:",
        "en": "🌐 Please choose your preferred language:\nزبان مورد نظر خود را انتخاب کنید:",
    },
    "lang_changed": {
        "fa": "✅ زبان ربات به <b>فارسی</b> تغییر یافت.",
        "en": "✅ Language changed to <b>English</b>.",
    },
    "back_btn": {"fa": "🔙 بازگشت", "en": "🔙 Back"},
    "cancel_btn": {"fa": "🚫 لغو", "en": "🚫 Cancel"},

    # --- shop / catalog ---
    "shop_empty": {"fa": "(فعلاً محصولی موجود نیست)", "en": "(No products available right now)"},
    "cat_unavailable": {"fa": "این دسته در دسترس نیست.", "en": "This category is unavailable."},
    "cat_header": {
        "fa": "📂 <b>{title}</b>\nمحصول مورد نظر را انتخاب کنید:",
        "en": "📂 <b>{title}</b>\nSelect a product:",
    },
    "cat_empty": {"fa": "(محصولی در این دسته موجود نیست)", "en": "(No products in this category)"},
    "prod_unavailable": {"fa": "این محصول در حال حاضر ناموجود است.", "en": "This product is currently out of stock."},
    "prod_not_found": {"fa": "محصول پیدا نشد.", "en": "Product not found."},
    "out_of_stock_tag": {"fa": "⛔️ ناموجود", "en": "⛔️ Out of Stock"},
    "prod_out_of_stock_line": {
        "fa": "⛔️ وضعیت: <b>ناموجود</b> (می‌توانید اعلان موجود شدن را فعال کنید)",
        "en": "⛔️ Status: <b>Out of Stock</b> (enable back-in-stock alert below)",
    },
    "stock_alert_on_btn": {"fa": "🔔 موجود شد خبرم کن", "en": "🔔 Notify Me When Available"},
    "stock_alert_off_btn": {"fa": "🔕 لغو اعلان موجودی", "en": "🔕 Cancel Stock Alert"},
    "stock_alert_added": {
        "fa": "🔔 اعلان فعال شد! به محض موجود شدن این محصول به شما خبر می‌دهیم.",
        "en": "🔔 Alert enabled! We'll notify you as soon as this product is back in stock.",
    },
    "stock_alert_removed": {
        "fa": "🔕 اعلان موجود شدن این محصول لغو شد.",
        "en": "🔕 Back-in-stock alert removed.",
    },
    "stock_alert_already_active": {
        "fa": "✅ این محصول در حال حاضر موجود است و می‌توانید سفارش دهید.",
        "en": "✅ This product is already in stock! You can order it now.",
    },
    "stock_back_in_stock_msg": {
        "fa": "🎉 <b>محصول «{title}» دوباره موجود شد!</b>\n\nهم‌اکنون می‌توانید از طریق دکمه زیر مشخصات را ببینید و سفارش خود را ثبت کنید:",
        "en": "🎉 <b>\"{title}\" is back in stock!</b>\n\nTap the button below to view details and place your order:",
    },
    "stock_buy_now_btn": {"fa": "🛒 مشاهده و خرید محصول", "en": "🛒 View & Order Now"},
    "comments_btn": {"fa": "💬 نظرات کاربران ({count})", "en": "💬 Reviews ({count})"},
    "comments_header": {"fa": "💬 <b>نظرات خریداران — {title}</b>", "en": "💬 <b>Buyer Reviews — {title}</b>"},
    "comments_empty": {
        "fa": "هنوز نظری برای این محصول ثبت نشده است.",
        "en": "No reviews have been posted for this product yet.",
    },
    "comment_write_btn": {"fa": "✍️ ثبت نظر شما", "en": "✍️ Write a Review"},
    "comment_Write_after_delivery_btn": {"fa": "✍️ ثبت نظر برای این محصول", "en": "✍️ Write a Review"},
    "comment_pending_note": {
        "fa": "⏳ نظر شما برای این محصول ثبت شده و در انتظار تایید ادمین است.",
        "en": "⏳ Your review has been submitted and is awaiting admin approval.",
    },
    "comment_prompt": {
        "fa": "✍️ نظر خود را درباره <b>{title}</b> در یک پیام متنی بنویسید و ارسال کنید:",
        "en": "✍️ Please type and send your review for <b>{title}</b>:",
    },
    "comment_only_buyers": {
        "fa": "فقط خریدارانی که سفارش این محصول را تحویل گرفته‌اند امکان ثبت نظر دارند.",
        "en": "Only verified buyers who have received this product can post a review.",
    },
    "comment_already_exists": {
        "fa": "شما قبلاً برای این محصول نظر ثبت کرده‌اید.",
        "en": "You have already submitted a review for this product.",
    },
    "comment_too_long": {
        "fa": "❗️ متن نظر حداکثر می‌تواند ۱۰۰۰ کاراکتر باشد. لطفاً کوتاه‌تر بنویسید:",
        "en": "❗️ Review text must be at most 1,000 characters. Please shorten it:",
    },
    "comment_submitted": {
        "fa": "✅ نظر شما ثبت شد و پس از تایید ادمین در صفحه محصول نمایش داده می‌شود. سپاس از همراهی شما! 🙏",
        "en": "✅ Thank you! Your review was submitted and will appear once approved by admin. 🙏",
    },
    "comment_approved_user": {
        "fa": "✅ نظر شما برای محصول <b>{title}</b> تایید و منتشر شد.",
        "en": "✅ Your review for <b>{title}</b> has been approved and published.",
    },
    "prev_page_btn": {"fa": "⬅️ صفحه قبل", "en": "⬅️ Prev"},
    "next_page_btn": {"fa": "صفحه بعد ➡️", "en": "Next ➡️"},
    "prod_price_unavailable": {
        "fa": "قیمت این محصول فعلاً قابل محاسبه نیست.",
        "en": "USD price is temporarily unavailable for this product.",
    },
    "duration_lifetime": {"fa": "دائمی", "en": "Lifetime"},
    "duration_days": {"fa": "{days} روزه", "en": "{days} days"},
    "prod_price_line": {"fa": "💰 قیمت: <b>{price}</b>", "en": "💰 Price: <b>{price}</b>"},
    "prod_duration_line": {"fa": "⏱ مدت: {duration}", "en": "⏱ Duration: {duration}"},
    "prod_gift_allowed": {"fa": "🎁 امکان پرداخت با موجودی هدیه", "en": "🎁 Payable with gift balance"},
    "prod_requires_info": {
        "fa": "📝 نیازمند ارسال اطلاعات اکانت پس از تایید پرداخت",
        "en": "📝 Account details required after payment confirmation",
    },
    "order_btn": {"fa": "🛒 ثبت سفارش", "en": "🛒 Order Now"},
    "guide_btn": {"fa": "📖 راهنما", "en": "📖 Guide"},
    "pfaq_btn": {"fa": "❓ سوالات متداول", "en": "❓ FAQ"},
    "prod_guide_header": {"fa": "📖 <b>راهنمای {title}</b>\n\n{guide}", "en": "📖 <b>{title} — Guide</b>\n\n{guide}"},
    "no_guide": {"fa": "راهنمایی ثبت نشده است.", "en": "No guide available yet."},
    "prod_faq_header": {"fa": "❓ <b>سوالات متداول {title}</b>", "en": "❓ <b>{title} — FAQ</b>"},
    "no_faq": {"fa": "سوالی ثبت نشده است.", "en": "No FAQs available yet."},
    "qty_prompt": {
        "fa": "🔢 تعداد <b>{title}</b> را انتخاب کنید یا عدد آن را ارسال کنید (حداکثر {max_qty}):",
        "en": "🔢 Select or type the quantity for <b>{title}</b> (1–{max_qty}):",
    },
    "qty_invalid": {
        "fa": "❗️ لطفاً یک عدد بین 1 تا {max_qty} ارسال کنید.",
        "en": "❗️ Please enter a number between 1 and {max_qty}.",
    },

    # --- invoice & payment ---
    "inv_title": {"fa": "🧾 <b>فاکتور سفارش #{id}</b>", "en": "🧾 <b>Order Invoice #{id}</b>"},
    "inv_product": {"fa": "📦 محصول: {title}", "en": "📦 Product: {title}"},
    "inv_qty": {"fa": "🔢 تعداد: {qty}", "en": "🔢 Quantity: {qty}"},
    "inv_unit": {"fa": "💵 قیمت واحد: {price}", "en": "💵 Unit Price: {price}"},
    "inv_subtotal": {"fa": "💰 جمع کل: {amount}", "en": "💰 Subtotal: {amount}"},
    "inv_discount": {"fa": "🏷 تخفیف: {amount}-", "en": "🏷 Discount: -{amount}"},
    "inv_payable": {"fa": "✅ قابل پرداخت: <b>{amount}</b>", "en": "✅ Total Due: <b>{amount}</b>"},
    "inv_from_gift": {"fa": "🎁 از موجودی هدیه: {amount}", "en": "🎁 From Gift Balance: {amount}"},
    "inv_from_cash": {"fa": "👛 از موجودی کیف پول: {amount}", "en": "👛 From Wallet Balance: {amount}"},
    "inv_card_due": {
        "fa": "💳 مبلغ کارت‌به‌کارت: <b>{amount}</b>",
        "en": "💳 Remaining to Pay (USDT): <b>{amount}</b>",
    },
    "inv_gift_not_allowed": {
        "fa": "ℹ️ موجودی هدیه برای این محصول قابل استفاده نیست.",
        "en": "ℹ️ Gift balance cannot be used for this product.",
    },
    "inv_gift_locked_invites": {
        "fa": "🔒 امکان استفاده از موجودی هدیه تا دعوت حداقل <b>{min_req}</b> نفر وجود ندارد (دعوت موفق فعال شما: {active} از {min_req}).",
        "en": "🔒 Gift balance cannot be used until you have at least <b>{min_req}</b> active referrals (current: {active} of {min_req}).",
    },
    "pay_btn": {"fa": "💳 پرداخت", "en": "💳 Pay Now"},
    "rm_disc_btn": {"fa": "❌ حذف کد تخفیف", "en": "❌ Remove Discount Code"},
    "add_disc_btn": {"fa": "🏷 کد تخفیف", "en": "🏷 Apply Discount Code"},
    "cancel_order_btn": {"fa": "🚫 لغو فرآیند خرید", "en": "🚫 Cancel Order"},
    "inv_invalid": {"fa": "این فاکتور دیگر معتبر نیست.", "en": "This invoice is no longer valid."},
    "disc_prompt": {"fa": "🏷 کد تخفیف را ارسال کنید:", "en": "🏷 Please send your discount code:"},
    "disc_applied": {
        "fa": "✅ کد تخفیف اعمال شد ({amount}).",
        "en": "✅ Discount code applied ({amount}).",
    },
    "disc_invalid": {"fa": "❌ کد تخفیف نامعتبر است.", "en": "❌ Invalid discount code."},
    "disc_expired": {"fa": "❌ این کد تخفیف منقضی شده است.", "en": "❌ This discount code has expired."},
    "disc_exhausted": {"fa": "❌ ظرفیت استفاده از این کد تمام شده است.", "en": "❌ This discount code has reached its usage limit."},
    "disc_wrong_product": {
        "fa": "❌ این کد تخفیف برای این محصول معتبر نیست.",
        "en": "❌ This discount code is not valid for this product.",
    },
    "disc_wrong_currency": {
        "fa": "❌ این کد تخفیف برای ارز فعلی معتبر نیست.",
        "en": "❌ This discount code is not valid for USD orders.",
    },
    "refunded_notice": {
        "fa": "↩️ مبلغ {amount} به کیف پول شما برگشت داده شد.",
        "en": "↩️ {amount} has been refunded to your wallet.",
    },
    "cannot_cancel_review": {
        "fa": "فیش شما در حال بررسی است و امکان لغو وجود ندارد.",
        "en": "Your payment proof is under review and cannot be cancelled.",
    },
    "order_cancelled": {"fa": "فرآیند خرید لغو شد.", "en": "Order cancelled."},
    "price_changed": {
        "fa": "قیمت محصول تغییر کرده است. فاکتور به‌روزرسانی شد.",
        "en": "Product price has changed. Your invoice was updated.",
    },
    "paid_wallet_ok_prefix": {
        "fa": "✅ پرداخت سفارش #{id} از کیف پول انجام شد.",
        "en": "✅ Order #{id} paid from your wallet.",
    },
    "paid_wallet_wait_delivery": {
        "fa": "✅ پرداخت سفارش #{id} از کیف پول انجام شد.\nسفارش شما ثبت شد؛ لطفاً منتظر بمانید تا ادمین اطلاعات اکانت را برایتان ارسال کند. 🙏",
        "en": "✅ Order #{id} paid from your wallet!\nPlease wait while our admin prepares and delivers your account. 🙏",
    },
    "receipt_deadline": {
        "fa": "⏰ مهلت ارسال رسید پرداخت: {hours} ساعت",
        "en": "⏰ Payment proof deadline: {hours} hours",
    },
    "wallet_reserved": {
        "fa": "👛 مبلغ {amount} از کیف پول شما رزرو شد.",
        "en": "👛 {amount} has been reserved from your wallet.",
    },
    "order_not_awaiting_receipt": {
        "fa": "❌ این سفارش دیگر در انتظار ارسال رسید نیست.",
        "en": "❌ This order is no longer awaiting payment proof.",
    },
    "order_receipt_received": {
        "fa": "✅ فیش سفارش #{id} دریافت شد و برای ادمین ارسال گردید.\nلطفاً منتظر تایید ادمین و ارسال اطلاعات اکانت بمانید. 🙏",
        "en": "✅ Payment proof for order #{id} received and sent for verification.\nPlease wait for admin confirmation. 🙏",
    },
    "send_photo_receipt": {
        "fa": "❗️ لطفاً <b>عکس فیش واریزی</b> را به صورت تصویر (Photo) ارسال کنید، یا روی دکمه لغو فرآیند خرید بزنید.",
        "en": "❗️ Please send a <b>payment screenshot (Photo)</b> or paste your <b>transaction hash (TxID)</b> as text.",
    },

    # --- post-payment customer info ---
    "info_prompt_multi": {
        "fa": "📝 لطفاً اطلاعات <b>مورد {idx} از {qty}</b> برای سفارش <b>#{id} ({title})</b> را ارسال کنید:",
        "en": "📝 Please send the details for <b>item {idx} of {qty}</b> for order <b>#{id} ({title})</b>:",
    },
    "info_prompt_single": {
        "fa": "📝 لطفاً اطلاعات مورد نیاز برای سفارش <b>#{id} ({title})</b> را ارسال کنید:",
        "en": "📝 Please send the required details for order <b>#{id} ({title})</b>:",
    },
    "info_format_label": {
        "fa": "📋 راهنما / فرمت:\n<b>{prompt}</b>",
        "en": "📋 Required format:\n<b>{prompt}</b>",
    },
    "info_fill_btn": {
        "fa": "📝 ثبت اطلاعات سفارش #{id}",
        "en": "📝 Submit Details for Order #{id}",
    },
    "info_not_pending": {
        "fa": "اطلاعات این سفارش قبلاً ثبت شده یا سفارش معتبر نیست.",
        "en": "Details for this order have already been submitted or the order is invalid.",
    },
    "info_empty_err": {
        "fa": "❗️ متن ارسالی نمی‌تواند خالی باشد.",
        "en": "❗️ Submitted text cannot be empty.",
    },
    "info_item_saved": {
        "fa": "✅ مورد {idx} از {qty} ثبت شد.",
        "en": "✅ Item {idx} of {qty} saved.",
    },
    "info_all_saved": {
        "fa": "✅ تمام اطلاعات سفارش <b>#{id}</b> ثبت شد و برای ادمین ارسال گردید.\nلطفاً منتظر بمانید تا ادمین سفارش شما را تکمیل و تحویل دهد. 🙏",
        "en": "✅ All details for order <b>#{id}</b> have been saved and sent to our team.\nPlease wait for delivery. 🙏",
    },
    "info_text_only": {
        "fa": "❗️ لطفاً اطلاعات درخواستی را به صورت <b>متن</b> ارسال کنید.",
        "en": "❗️ Please send the requested details as a <b>text message</b>.",
    },

    # --- wallet & top-ups ---
    "topup_btn": {"fa": "➕ افزایش موجودی", "en": "➕ Top Up (USDT)"},
    "topup_prompt_fa": {
        "fa": "💵 مبلغ افزایش موجودی را به <b>تومان</b> وارد کنید (حداقل {min_amount}):",
        "en": "💵 Enter the top-up amount in <b>USD ($)</b> (minimum {min_amount}, e.g. 5 or 12.50):",
    },
    "topup_min_err": {
        "fa": "❗️ لطفاً مبلغی حداقل برابر {min_amount} وارد کنید.",
        "en": "❗️ Please enter a valid amount of at least {min_amount} (e.g. 5 or 12.50).",
    },
    "topup_max_err": {
        "fa": "❗️ مبلغ واردشده بیش از سقف مجاز است.",
        "en": "❗️ Amount exceeds the maximum allowed per top-up ($10,000).",
    },
    "topup_cancelled": {
        "fa": "🚫 فرآیند افزایش موجودی لغو شد.",
        "en": "🚫 Top-up cancelled.",
    },
    "topup_invalid": {
        "fa": "❌ این درخواست شارژ دیگر معتبر نیست.",
        "en": "❌ This top-up request is no longer valid.",
    },
    "topup_receipt_received": {
        "fa": "✅ فیش افزایش موجودی #{id} به مبلغ {amount} دریافت شد.\nپس از تایید ادمین، موجودی شما شارژ خواهد شد. 🙏",
        "en": "✅ Payment proof for top-up #{id} ({amount}) received.\nYour wallet will be credited once verified by admin. 🙏",
    },

    # --- subscriptions ---
    "no_subs": {
        "fa": "📦 شما هنوز اشتراکی خریداری نکرده‌اید.",
        "en": "📦 You don't have any subscriptions yet.",
    },
    "pending_info_header": {
        "fa": "📝 <b>سفارش‌های منتظر تکمیل اطلاعات</b>",
        "en": "📝 <b>Orders Awaiting Your Details</b>",
    },
    "pending_info_line": {
        "fa": "🔸 سفارش #{id} — {title} ({done}/{qty} ثبت شده)",
        "en": "🔸 Order #{id} — {title} ({done}/{qty} submitted)",
    },
    "pending_info_btn": {
        "fa": "📝 تکمیل اطلاعات سفارش #{id}",
        "en": "📝 Complete Order #{id} Details",
    },
    "active_orders_header": {
        "fa": "⚙️ <b>سفارش‌های در جریان</b>",
        "en": "⚙️ <b>Orders in Progress</b>",
    },
    "active_order_waiting_line": {
        "fa": "⏳ سفارش #{id} — {title} (در انتظار شروع پردازش)",
        "en": "⏳ Order #{id} — {title} (Awaiting processing)",
    },
    "active_order_processing_line": {
        "fa": "⚙️ سفارش #{id} — {title} (در حال پردازش)",
        "en": "⚙️ Order #{id} — {title} (Processing)",
    },
    "active_order_ready_line": {
        "fa": "📬 سفارش #{id} — {title} (پردازش تکمیل شد — آماده تحویل)",
        "en": "📬 Order #{id} — {title} (Processed — Ready for delivery)",
    },
    "subs_header": {"fa": "📦 <b>اشتراک‌های من</b>", "en": "📦 <b>My Subscriptions</b>"},
    "renew_btn": {"fa": "🔁 تمدید #{id} ({title})", "en": "🔁 Renew #{id} ({title})"},
    "renew_unavailable": {
        "fa": "امکان تمدید این اشتراک وجود ندارد.",
        "en": "This subscription cannot be renewed.",
    },
    "renew_out_of_stock": {
        "fa": "این محصول در حال حاضر موجود نیست. با پشتیبانی تماس بگیرید.",
        "en": "This product is currently unavailable. Please contact support.",
    },

    # --- FAQ & referral ---
    "faq_no_cats": {"fa": "(هنوز دسته‌بندی ثبت نشده است)", "en": "(No categories available yet)"},
    "faq_cat_header": {
        "fa": "❓ <b>سوالات متداول — {title}</b>",
        "en": "❓ <b>FAQ — {title}</b>",
    },
    "ref_invited": {"fa": "👥 کل دعوت‌شده‌ها: <b>{n}</b> نفر", "en": "👥 Total Invited: <b>{n}</b>"},
    "ref_success": {
        "fa": "✅ دعوت‌های موفق: <b>{ok}</b> (ظرفیت مصرف‌شده: {used} از {cap})",
        "en": "✅ Successful Invites: <b>{ok}</b> (Slots used: {used} of {cap})",
    },
    "ref_earned": {
        "fa": "💰 موجودی جمع‌شده از دعوت‌ها: <b>{amount}</b>",
        "en": "💰 Total Earned from Invites: <b>{amount}</b>",
    },
    "ref_current_gift": {
        "fa": "🎁 موجودی هدیه فعلی شما: <b>{amount}</b>",
        "en": "🎁 Current Gift Balance: <b>{amount}</b>",
    },
    "ref_unlock_progress": {
        "fa": "🔒 شرط استفاده از هدیه: دعوت حداقل <b>{min_req}</b> نفر (فعلی: {active} از {min_req})",
        "en": "🔒 Required to unlock gift balance: at least <b>{min_req}</b> active referrals ({active} of {min_req})",
    },
    "ref_unlocked": {
        "fa": "🔓 امکان استفاده از موجودی هدیه برای شما <b>فعال</b> است.",
        "en": "🔓 Gift balance usage is <b>unlocked</b> for your account.",
    },
    "wallet_gift_locked": {
        "fa": "🔒 استفاده از موجودی هدیه تا دعوت حداقل <b>{min_req}</b> نفر قفل است (فعلی: {active} از {min_req}).",
        "en": "🔒 Gift balance is locked until you invite at least <b>{min_req}</b> active friends ({active} of {min_req}).",
    },
    "ref_link_label": {
        "fa": "🔗 لینک اختصاصی شما (برای کپی لمس کنید):",
        "en": "🔗 Your Referral Link (tap to copy):",
    },
    "ref_reward_notice": {
        "fa": "🎉 یک دعوت موفق! مبلغ {amount} به موجودی هدیه شما اضافه شد.",
        "en": "🎉 Successful referral! {amount} has been added to your gift balance.",
    },
    "ref_revoke_blocked": {
        "fa": "⚠️ یکی از دوستان دعوت‌شده شما ربات را بلاک کرد و مبلغ {amount} از موجودی هدیه شما کسر شد.",
        "en": "⚠️ One of your invited friends blocked the bot, so {amount} was deducted from your gift balance.",
    },
    "ref_revoke_left": {
        "fa": "⚠️ یکی از دوستان دعوت‌شده شما از کانال خارج شد و مبلغ {amount} از موجودی هدیه شما کسر شد.",
        "en": "⚠️ One of your invited friends left the channel, so {amount} was deducted from your gift balance.",
    },

    # --- admin -> user notifications & scheduled jobs ---
    "order_approved_prefix": {
        "fa": "✅ فیش سفارش #{id} تایید شد!",
        "en": "✅ Payment for order #{id} verified!",
    },
    "order_approved_wait": {
        "fa": "✅ فیش سفارش #{id} تایید شد!\nلطفاً منتظر بمانید تا ادمین اطلاعات اکانت را برایتان ارسال کند. 🙏",
        "en": "✅ Payment for order #{id} verified!\nPlease wait while our admin prepares and delivers your account. 🙏",
    },
    "topup_approved_user": {
        "fa": "✅ فیش افزایش موجودی #{id} تایید شد!\nمبلغ {amount} به کیف پول شما اضافه شد.\n💵 موجودی نقدی فعلی: {balance}",
        "en": "✅ Top-up #{id} verified!\n{amount} has been added to your wallet.\n💵 Current Cash Balance: {balance}",
    },
    "order_rejected_user": {
        "fa": "❌ فیش سفارش #{id} رد شد.\nدلیل: {reason}{extra}",
        "en": "❌ Payment for order #{id} was rejected.\nReason: {reason}{extra}",
    },
    "order_rejected_refund_extra": {
        "fa": "\n↩️ مبلغ {amount} رزروشده به کیف پولتان برگشت.",
        "en": "\n↩️ Reserved {amount} has been refunded to your wallet.",
    },
    "topup_rejected_user": {
        "fa": "❌ فیش افزایش موجودی #{id} رد شد.\nدلیل: {reason}",
        "en": "❌ Top-up #{id} was rejected.\nReason: {reason}",
    },
    "revision_prefix": {
        "fa": "⚠️ پیام ادمین درباره سفارش #{id}:\n<b>{reason}</b>\n\nلطفاً اطلاعات را مجدداً ارسال کنید.",
        "en": "⚠️ Admin note regarding order #{id}:\n<b>{reason}</b>\n\nPlease re-submit your details.",
    },
    "order_delivered_header": {
        "fa": "🎉 <b>سفارش #{id} ({title}) تحویل داده شد!</b>",
        "en": "🎉 <b>Order #{id} ({title}) has been delivered!</b>",
    },
    "order_processing_user": {
        "fa": "⚙️ سفارش <b>#{id} ({title})</b> توسط ادمین در وضعیت <b>«در حال پردازش»</b> قرار گرفت.\nپس از تکمیل فرآیند، اطلاعات محصول برای شما ارسال خواهد شد. 🙏",
        "en": "⚙️ Your order <b>#{id} ({title})</b> is now <b>Being Processed</b> by our admin.\nYour product will be delivered here as soon as processing completes. 🙏",
    },
    "order_failed_refund_user": {
        "fa": "❌ متاسفانه پردازش سفارش <b>#{id} ({title})</b> امکان‌پذیر نبود و سفارش لغو شد.\nدلیل: {reason}\n↩️ کل مبلغ پرداختی (<b>{amount}</b>) به کیف پول شما در ربات برگشت داده شد.",
        "en": "❌ Unfortunately, order <b>#{id} ({title})</b> could not be fulfilled and was cancelled.\nReason: {reason}\n↩️ Your full payment (<b>{amount}</b>) has been refunded to your bot wallet.",
    },
    "sub_reminder_1d": {"fa": "کمتر از ۱ روز", "en": "less than 1 day"},
    "sub_reminder_3d": {"fa": "کمتر از ۳ روز", "en": "less than 3 days"},
    "sub_reminder_msg": {
        "fa": "⏰ <b>یادآوری پایان اشتراک</b>\n\nاشتراک <b>#{id} ({title})</b> شما رو به پایان است ({remaining}).\nبرای جلوگیری از قطع دسترسی، می‌توانید با خرید محصول جدید اشتراک خود را تمدید کنید:",
        "en": "⏰ <b>Subscription Expiry Reminder</b>\n\nYour subscription <b>#{id} ({title})</b> is expiring soon ({remaining}).\nTo keep uninterrupted access, please purchase a renewal below:",
    },
    "sub_reminder_btn": {"fa": "🔁 تمدید / خرید مجدد اشتراک", "en": "🔁 Renew / Repurchase"},
    "order_expired_refund": {
        "fa": "⌛️ مهلت ارسال رسید سفارش #{id} تمام شد و سفارش منقضی گردید.\n↩️ مبلغ {amount} رزروشده به کیف پول شما برگشت داده شد.",
        "en": "⌛️ Payment deadline for order #{id} expired.\n↩️ Reserved {amount} has been refunded to your wallet.",
    },
}


def norm_lang(lang: str | None) -> str:
    return "en" if lang == "en" else "fa"


def t(key: str, lang: str | None = "fa", **kwargs) -> str:
    code = norm_lang(lang)
    entry = STRINGS.get(key, {})
    template = entry.get(code) or entry.get("fa") or key
    return render(template, **kwargs) if kwargs else template
