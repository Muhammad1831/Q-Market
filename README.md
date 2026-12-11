# Q Market — ربات فروشگاهی اکانت‌های هوش مصنوعی

ربات تلگرامی فروشگاه اکانت‌های AI با `aiogram 3` و `SQLite` (کاملاً رایگان).

## امکانات
- عضویت اجباری در کانال (`@qubit_10`) با دکمه «بررسی عضویت»
- فروشگاه با دسته‌بندی، محصول، راهنما و سوالات متداول هر محصول
- فاکتور هوشمند: پرداخت از کیف پول (هدیه + نقدی)، کارت‌به‌کارت، یا ترکیبی + کد تخفیف
- تایید/رد فیش واریزی با دکمه و تحویل اکانت با ریپلای ادمین روی پیام سفارش
- «اشتراک‌های من» با شمارشگر زمان باقی‌مانده، یادآوری خودکار ۳ روز و ۱ روز مانده، و دکمه تمدید
- کیف پول دوگانه (نقدی / هدیه) با نمایش معادل دلاری (به‌روزرسانی ۵ بار در روز از نوبیتکس/والکس + تنظیم دستی)
- معرفی دوستان (پاداش ۳۰هزار تومانی، سقف ۱۰ نفر، کسر هدیه مصرف‌نشده در صورت بلاک ربات یا خروج از کانال)
- پنل ادمین کامل داخل تلگرام (`/admin`) و بکاپ دیتابیس (`/backup`)

## اجرای محلی (تست)
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env   # سپس BOT_TOKEN و ADMIN_IDS را پر کنید
python -m bot.main
```
اگر در ایران تست می‌کنید، `PROXY_URL=http://127.0.0.1:10809` را در `.env` قرار دهید.

## استقرار روی Oracle Cloud (Always Free)
1. یک VM با Ubuntu 22.04 بسازید و با SSH وصل شوید.
2. پیش‌نیازها را نصب کنید:
   ```bash
   sudo apt update && sudo apt install -y python3-venv git
   ```
3. پروژه را کلون کنید و محیط مجازی بسازید:
   ```bash
   git clone <REPO_URL> ~/q_market
   cd ~/q_market
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
4. فایل `.env` را از روی `.env.example` بسازید و مقادیر را وارد کنید (`BOT_TOKEN`, `ADMIN_IDS`, `CHANNEL_USERNAME`).
5. سرویس systemd را نصب و اجرا کنید:
   ```bash
   sudo cp deploy/qmarket.service /etc/systemd/system/qmarket.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now qmarket
   sudo systemctl status qmarket
   ```
   برای دیدن لاگ‌ها: `journalctl -u qmarket -f`
6. **مهم:** ربات را در کانال `@qubit_10` ادمین کنید تا بررسی عضویت و تشخیص خروج کار کند.
7. در ربات `/admin` را بزنید و دسته‌ها، محصولات، شماره کارت و متن‌ها را تنظیم کنید.

## تست‌ها
```bash
pip install -r requirements-dev.txt
pytest -q
```
