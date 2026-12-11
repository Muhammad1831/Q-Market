import math
from datetime import datetime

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


def fmt(n: int | float) -> str:
    return f"{int(n):,}"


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


def fmt_remaining(expires_at: datetime | None, now: datetime | None = None) -> str:
    if expires_at is None:
        return "♾ دائمی"
    now = now or datetime.utcnow()
    delta = expires_at - now
    secs = delta.total_seconds()
    if secs <= 0:
        return "⛔️ منقضی شده"
    days = int(secs // 86400)
    hours = int((secs % 86400) // 3600)
    if days > 0:
        return f"⏳ {days} روز و {hours} ساعت مانده"
    minutes = math.ceil((secs % 3600) / 60)
    return f"⏳ {hours} ساعت و {minutes} دقیقه مانده"
