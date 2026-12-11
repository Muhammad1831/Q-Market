<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/showroom/banner-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/showroom/banner-light.svg" />
  <img src="docs/showroom/banner-light.svg" width="100%" alt="Q-Market — Subscription and Dual-Wallet Telegram Bot" />
</picture>

<p align="center">
  <a href="https://t.me/Qubit_Market_Bot"><b>LIVE BOT (@QUBIT_MARKET_BOT) ↗</b></a> &nbsp;·&nbsp;
  <a href="https://t.me/qubit_10"><b>QUBIT COMMUNITY ↗</b></a> &nbsp;·&nbsp;
  <a href="#architecture--checkout-flow"><b>ARCHITECTURE ↓</b></a> &nbsp;·&nbsp;
  <a href="#run--test-locally"><b>RUN &amp; TEST ↓</b></a>
</p>

## Overview

**Q-Market** is an asynchronous Python storefront and subscription-lifecycle bot built with **`aiogram 3`** and **`SQLite`** for the [Qubit](https://t.me/qubit_10) developer & AI community. It handles catalog browsing, hybrid wallet/receipt payments, live USD/IRR exchange-rate synchronization, automated subscription renewal reminders, referral anti-abuse accounting, and full in-Telegram store administration—running reliably on an Always-Free Linux VM with zero external SaaS dependencies.

---

## Production Interface Captures

Real captures from the live Telegram bot (`@Qubit_Market_Bot`), localized in Persian for its community audience:

<p align="center">
  <img src="docs/showroom/main-menu.png" width="46%" alt="Customer storefront main keyboard: Shop, Wallet, My Subscriptions, Support, Referrals, FAQ, and Guide" />
</p>

<p align="center">
  <img src="docs/showroom/admin-panel.png" width="45%" alt="In-Telegram Admin Console (/admin): Catalog, Pending Orders, Settings, FX Rate, Discount Codes, Users, Broadcast, Analytics, and DB Backup" />
  <img src="docs/showroom/discount-codes.png" width="45%" alt="Admin discount code manager showing active percentage coupon with usage quota" />
</p>

<p align="center">
  <sub>Top: Customer navigation keyboard · Bottom left: Full in-Telegram <code>/admin</code> operations console · Bottom right: Quota-tracked discount code manager</sub>
</p>

---

## Core Engineering Capabilities

- **Dual-Balance Wallet Ledger (`bot/services/wallet.py`):** Tracks **cash balance** and **promotional/referral credit** separately, displaying live USD equivalents refreshed 5× daily from exchange APIs with manual admin override fallback.
- **Hybrid Invoice & Checkout Engine (`bot/services/orders.py`):** Supports full wallet payment, manual bank-transfer receipt upload, or split payment (auto-deducting promo + cash balance first) combined with quota-limited percentage/fixed discount codes.
- **One-Tap Admin Fulfillment (`bot/handlers/admin/receipts.py`):** Admins approve or reject payment receipts via inline buttons and fulfill orders simply by replying to the order ticket inside Telegram.
- **Automated Subscription Lifecycle (`bot/jobs.py`):** Background scheduled tasks track remaining subscription time, dispatch **T-3 day** and **T-1 day** renewal reminders, and expose one-tap renewal flows.
- **Anti-Abuse Referral System:** Credits referral rewards (capped per user) while automatically clawing back *unspent* promotional credit if a referred account blocks the bot or leaves the community channel (`@qubit_10`).
- **Self-Contained Operations:** Full `/admin` CRUD panel (categories, products, copy, broadcast, analytics) plus instant `/backup` SQLite snapshot export and a hardened `systemd` unit (`deploy/qmarket.service`).

---

## Architecture & Checkout Flow

```mermaid
flowchart LR
    TG["Telegram Client\n(Customer / Admin)"]
    Handlers["aiogram 3 Routers & FSM\n(bot/handlers/)"]
    Services["Domain Services\n(orders · wallet · rates · referrals · jobs)"]
    DB[("SQLite Database\n(bot/db/)")]
    FX["Live FX Feed\n(Scheduled 5x/day + Fallback)"]

    TG <--> Handlers
    Handlers --> Services
    Services <--> DB
    FX --> Services
```

```text
q_market/
├── bot/
│   ├── config.py                # Typed .env configuration (BOT_TOKEN, ADMIN_IDS, PROXY_URL)
│   ├── main.py                  # Dispatcher bootstrap & background scheduler startup
│   ├── jobs.py                  # Periodic FX sync, expiry reminders (T-3d / T-1d), membership checks
│   ├── states.py                # aiogram 3 FSM states for checkout, top-ups, and admin CRUD
│   ├── db/                      # Schema models, connection management, initial seed helpers
│   ├── services/                # Pure business logic (wallet ledger, orders, topups, FX rates, settings)
│   └── handlers/                # Separated customer & /admin inline routers
├── deploy/
│   └── qmarket.service          # Production Ubuntu systemd unit
└── tests/                       # Automated pytest suite (orders, FX rates, referrals, scheduled jobs)
```

---

## Run & Test Locally

```bash
git clone https://github.com/Muhammad1831/Q-Market.git
cd Q-Market

python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env   # Fill in BOT_TOKEN, ADMIN_IDS, and CHANNEL_USERNAME
python -m bot.main
```

### Run Automated Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

---

## Production Deployment (Ubuntu / `systemd`)

1. Clone onto an Ubuntu 22.04+ VM, create `.venv`, install `requirements.txt`, and configure `.env`.
2. Install and enable the service unit:
   ```bash
   sudo cp deploy/qmarket.service /etc/systemd/system/qmarket.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now qmarket
   ```
3. Grant the bot administrator rights in the community channel so membership verification and leave-detection events fire reliably.

---

## License & Contact

Released under the [MIT License](LICENSE).  
**Muhammad Saleh** — [Email](mailto:Muhammadsaleh1831@gmail.com) · [LinkedIn](https://www.linkedin.com/in/muhammad-saleh-95a80427b) · [GitHub](https://github.com/Muhammad1831)
