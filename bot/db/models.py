from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bot.db.base import Base


def utcnow() -> datetime:
    return datetime.utcnow()


def _pick(fa_val: str | None, en_val: str | None, lang: str) -> str:
    if lang == "en" and en_val and en_val.strip():
        return en_val
    return fa_val or ""


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)  # telegram id
    username: Mapped[str | None] = mapped_column(String(64))
    full_name: Mapped[str] = mapped_column(String(256), default="")
    lang: Mapped[str] = mapped_column(String(8), default="fa")
    cash_balance: Mapped[int] = mapped_column(Integer, default=0)  # Toman
    gift_balance: Mapped[int] = mapped_column(Integer, default=0)  # Toman
    usd_cash_cents: Mapped[int] = mapped_column(Integer, default=0)  # USD cents
    usd_gift_cents: Mapped[int] = mapped_column(Integer, default=0)  # USD cents
    referred_by: Mapped[int | None] = mapped_column(BigInteger, index=True)
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False)
    member_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    blocked_bot: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(128))
    title_en: Mapped[str] = mapped_column(String(128), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    products: Mapped[list[Product]] = relationship(back_populates="category", cascade="all, delete-orphan")

    def t_title(self, lang: str = "fa") -> str:
        return _pick(self.title, self.title_en, lang)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(128))
    title_en: Mapped[str] = mapped_column(String(128), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    description_en: Mapped[str] = mapped_column(Text, default="")
    guide: Mapped[str] = mapped_column(Text, default="")
    guide_en: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[int] = mapped_column(Integer, default=0)  # Toman
    price_usd_cents: Mapped[int | None] = mapped_column(Integer)  # Optional explicit USD cents
    duration_days: Mapped[int | None] = mapped_column(Integer)  # None = lifetime
    input_prompt: Mapped[str] = mapped_column(Text, default="")  # info requested from buyer after payment
    input_prompt_en: Mapped[str] = mapped_column(Text, default="")
    gift_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    category: Mapped[Category] = relationship(back_populates="products")

    def t_title(self, lang: str = "fa") -> str:
        return _pick(self.title, self.title_en, lang)

    def t_description(self, lang: str = "fa") -> str:
        return _pick(self.description, self.description_en, lang)

    def t_guide(self, lang: str = "fa") -> str:
        return _pick(self.guide, self.guide_en, lang)

    def t_input_prompt(self, lang: str = "fa") -> str:
        if not (self.input_prompt or "").strip():
            return ""
        return _pick(self.input_prompt, self.input_prompt_en, lang)


class FAQ(Base):
    __tablename__ = "faqs"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(String(256))
    question_en: Mapped[str] = mapped_column(String(256), default="")
    answer: Mapped[str] = mapped_column(Text)
    answer_en: Mapped[str] = mapped_column(Text, default="")

    def t_question(self, lang: str = "fa") -> str:
        return _pick(self.question, self.question_en, lang)

    def t_answer(self, lang: str = "fa") -> str:
        return _pick(self.answer, self.answer_en, lang)


class Discount(Base):
    __tablename__ = "discounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(16))  # percent | fixed
    currency: Mapped[str] = mapped_column(String(8), default="TMN")  # TMN | USD (for fixed)
    value: Mapped[int] = mapped_column(Integer)  # percent (1-100) or Toman / USD cents
    max_uses: Mapped[int | None] = mapped_column(Integer)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class OrderStatus:
    DRAFT = "draft"  # invoice shown, nothing paid
    AWAITING_RECEIPT = "awaiting_receipt"  # wallet part reserved, waiting for card/USDT receipt
    AWAITING_APPROVAL = "awaiting_approval"  # receipt sent to admin
    AWAITING_INFO = "awaiting_info"  # paid, waiting for buyer to submit required account info
    AWAITING_DELIVERY = "awaiting_delivery"  # paid (+ info submitted if required), waiting for admin to start processing
    PROCESSING = "processing"  # admin started processing the order
    READY_TO_DELIVER = "ready_to_deliver"  # admin finished processing, ready for reply-delivery
    DELIVERED = "delivered"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    product_title: Mapped[str] = mapped_column(String(128))
    currency: Mapped[str] = mapped_column(String(8), default="TMN")  # TMN | USD (cents)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[int] = mapped_column(Integer)
    duration_days: Mapped[int | None] = mapped_column(Integer)  # snapshot of product duration
    input_prompt: Mapped[str] = mapped_column(Text, default="")  # snapshot of product prompt
    customer_inputs: Mapped[str] = mapped_column(Text, default="[]")  # JSON list[str]
    discount_id: Mapped[int | None] = mapped_column(ForeignKey("discounts.id", ondelete="SET NULL"))
    discount_code: Mapped[str | None] = mapped_column(String(64))
    discount_amount: Mapped[int] = mapped_column(Integer, default=0)
    paid_gift: Mapped[int] = mapped_column(Integer, default=0)
    paid_cash: Mapped[int] = mapped_column(Integer, default=0)
    card_due: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default=OrderStatus.DRAFT, index=True)
    receipt_file_id: Mapped[str | None] = mapped_column(String(256))
    receipt_text: Mapped[str | None] = mapped_column(Text)  # e.g. USDT TxID
    reject_reason: Mapped[str | None] = mapped_column(Text)
    renew_of: Mapped[int | None] = mapped_column(Integer)  # subscription id being renewed
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime)

    @property
    def subtotal(self) -> int:
        return self.unit_price * self.quantity

    @property
    def payable(self) -> int:
        return max(self.subtotal - self.discount_amount, 0)

    @property
    def requires_input(self) -> bool:
        return bool((self.input_prompt or "").strip())

    @property
    def inputs_list(self) -> list[str]:
        try:
            data = json.loads(self.customer_inputs or "[]")
            return [str(x) for x in data] if isinstance(data, list) else []
        except (ValueError, TypeError):
            return []


class TopUp(Base):
    __tablename__ = "topups"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    currency: Mapped[str] = mapped_column(String(8), default="TMN")  # TMN | USD (cents)
    amount: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="awaiting_receipt")  # awaiting_approval/approved/rejected/cancelled/expired
    receipt_file_id: Mapped[str | None] = mapped_column(String(256))
    receipt_text: Mapped[str | None] = mapped_column(Text)
    reject_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(128))
    delivered_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    reminded_3d: Mapped[bool] = mapped_column(Boolean, default=False)
    reminded_1d: Mapped[bool] = mapped_column(Boolean, default=False)


class ReferralStatus:
    PENDING = "pending"
    SUCCESS = "success"
    REVOKED = "revoked"
    NO_REWARD = "no_reward"  # cap reached


class Referral(Base):
    __tablename__ = "referrals"

    id: Mapped[int] = mapped_column(primary_key=True)
    inviter_id: Mapped[int] = mapped_column(BigInteger, index=True)
    invitee_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    status: Mapped[str] = mapped_column(String(16), default=ReferralStatus.PENDING)
    currency: Mapped[str] = mapped_column(String(8), default="TMN")  # TMN | USD (cents)
    reward: Mapped[int] = mapped_column(Integer, default=0)
    consumed: Mapped[int] = mapped_column(Integer, default=0)  # part of reward already spent
    clawed_back: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    kind: Mapped[str] = mapped_column(String(32))  # topup/purchase/referral/revoke/admin/refund
    wallet: Mapped[str] = mapped_column(String(16))  # cash | gift | usd_cash | usd_gift
    amount: Mapped[int] = mapped_column(Integer)
    ref: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, server_default=func.current_timestamp())


class AdminMessage(Base):
    """Maps messages sent to admins back to the order/topup they belong to."""

    __tablename__ = "admin_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    message_id: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(String(16))  # order | topup
    ref_id: Mapped[int] = mapped_column(Integer, index=True)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class ProductAlert(Base):
    """Users waiting to be notified when an out-of-stock (inactive) product is reactivated."""

    __tablename__ = "product_alerts"
    __table_args__ = (UniqueConstraint("product_id", "user_id", name="uq_product_alert_user"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CommentStatus:
    PENDING = "pending"
    APPROVED = "approved"


class ProductComment(Base):
    """Verified buyer comments on products, moderated by admins."""

    __tablename__ = "product_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), index=True)
    author_name: Mapped[str] = mapped_column(String(128), default="")
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default=CommentStatus.PENDING, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
