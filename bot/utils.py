from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math

_FA = "۰۱۲۳۴۵۶۷۸۹"
_AR = "٠١٢٣٤٥٦٧٨٩"
_TRANS = str.maketrans({**{c: str(i) for i, c in enumerate(_FA)}, **{c: str(i) for i, c in enumerate(_AR)}})


def normalize_digits(text: str) -> str:
    return text.translate(_TRANS)


def parse_int(text: str | None) -> int | None:
    """Parse a user-typed integer, accepting Persian digits and separators. Allows leading +/-."""
    if not text:
        return None
    t = normalize_digits(text).strip().replace(",", "").replace("٬", "").replace("،", "").replace(" ", "")
    try:
        return int(t)
    except ValueError:
        return None


def parse_usd_cents(text: str | None, allow_negative: bool = False) -> int | None:
    """Parse a dollar string like '4.99', '$10', '-2.5' into integer cents (499, 1000, -250)."""
    if not text:
        return None
    t = (
        normalize_digits(text)
        .strip()
        .replace("$", "")
        .replace("USDT", "")
        .replace("usdt", "")
        .replace(",", "")
        .replace(" ", "")
    )
    if not t:
        return None
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    if not d.is_finite():
        return None
    cents = int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if cents < 0 and not allow_negative:
        return None
    return cents


def fmt(n: int | float) -> str:
    return f"{int(n):,}"


def fmt_cents(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    v = abs(int(cents))
    return f"{sign}${v / 100:,.2f}"


def fmt_money(amount: int, currency: str = "TMN", lang: str = "fa") -> str:
    if currency == "USD":
        return fmt_cents(amount)
    unit = "Toman" if lang == "en" else "تومان"
    return f"{fmt(amount)} {unit}"


class _SafeDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def render(template: str, **kwargs) -> str:
    """str.format that leaves unknown {placeholders} untouched (admin-edited texts)."""
    try:
        return template.format_map(_SafeDict(**kwargs))
    except (ValueError, IndexError):
        return template


def fmt_usd(toman: int, rate: int) -> str:
    if rate <= 0:
        return "—"
    return f"{toman / rate:,.2f}$"


def fmt_remaining(expires_at: datetime | None, now: datetime | None = None, lang: str = "fa") -> str:
    if expires_at is None:
        return "♾ Lifetime" if lang == "en" else "♾ دائمی"
    now = now or datetime.utcnow()
    delta = expires_at - now
    secs = delta.total_seconds()
    if secs <= 0:
        return "⛔️ Expired" if lang == "en" else "⛔️ منقضی شده"
    days = int(secs // 86400)
    hours = int((secs % 86400) // 3600)
    if days > 0:
        if lang == "en":
            return f"⏳ {days}d {hours}h remaining"
        return f"⏳ {days} روز و {hours} ساعت مانده"
    minutes = math.ceil((secs % 3600) / 60)
    if lang == "en":
        return f"⏳ {hours}h {minutes}m remaining"
    return f"⏳ {hours} ساعت و {minutes} دقیقه مانده"
