from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Referral, ReferralStatus, User
from bot.services import settings, wallet


@dataclass
class RewardResult:
    inviter_id: int
    amount: int
    currency: str = "TMN"


async def register(session: AsyncSession, invitee: User, inviter_id: int) -> bool:
    """Called for brand-new users that arrived with a referral link."""
    if inviter_id == invitee.id:
        return False
    inviter = await session.get(User, inviter_id)
    if inviter is None:
        return False
    exists = await session.scalar(select(Referral).where(Referral.invitee_id == invitee.id))
    if exists:
        return False
    invitee.referred_by = inviter_id
    session.add(Referral(inviter_id=inviter_id, invitee_id=invitee.id))
    await session.flush()
    return True


async def counted_successes(session: AsyncSession, inviter_id: int) -> int:
    """Successful invites that occupy a slot (revoked ones still count, slots are not freed)."""
    return await session.scalar(
        select(func.count(Referral.id)).where(
            Referral.inviter_id == inviter_id,
            Referral.status.in_([ReferralStatus.SUCCESS, ReferralStatus.REVOKED]),
        )
    ) or 0


async def active_successes(session: AsyncSession, inviter_id: int) -> int:
    """Currently active successful invites (excludes revoked/left invitees)."""
    return await session.scalar(
        select(func.count(Referral.id)).where(
            Referral.inviter_id == inviter_id,
            Referral.status == ReferralStatus.SUCCESS,
        )
    ) or 0


async def gift_eligibility(session: AsyncSession, user_id: int) -> tuple[bool, int, int]:
    """Return (can_spend_gift, active_successful_invites, min_required_invites)."""
    min_req = await settings.get_int(session, "referral_min_invites")
    if min_req <= 0:
        return True, 0, 0
    active = await active_successes(session, user_id)
    return active >= min_req, active, min_req


async def on_verified(session: AsyncSession, invitee: User) -> RewardResult | None:
    """Invitee passed channel check for the first time -> reward the inviter (if capacity left)."""
    ref = await session.scalar(
        select(Referral).where(Referral.invitee_id == invitee.id, Referral.status == ReferralStatus.PENDING)
    )
    if ref is None:
        return None
    inviter = await session.get(User, ref.inviter_id)
    if inviter is None:
        ref.status = ReferralStatus.NO_REWARD
        return None
    cap = await settings.get_int(session, "referral_cap")
    if await counted_successes(session, inviter.id) >= cap:
        ref.status = ReferralStatus.NO_REWARD
        await session.flush()
        return None

    if inviter.lang == "en":
        currency = "USD"
        reward = await settings.get_usd_cents(session, "referral_reward_usd")
    else:
        currency = "TMN"
        reward = await settings.get_int(session, "referral_reward")

    _, gift_w = wallet.wallet_keys(currency)
    ref.status = ReferralStatus.SUCCESS
    ref.currency = currency
    ref.reward = reward
    await wallet.change(session, inviter, gift_w, reward, "referral", f"ref:{invitee.id}")
    return RewardResult(inviter.id, reward, currency=currency)


async def revoke(session: AsyncSession, invitee_id: int) -> RewardResult | None:
    """Invitee blocked the bot or left the channel -> claw back the unspent part of the reward."""
    ref = await session.scalar(
        select(Referral).where(Referral.invitee_id == invitee_id, Referral.status == ReferralStatus.SUCCESS)
    )
    if ref is None:
        return None
    inviter = await session.get(User, ref.inviter_id)
    ref.status = ReferralStatus.REVOKED
    curr = ref.currency or "TMN"
    claw = 0
    if inviter is not None:
        _, gift_bal = wallet.user_balances(inviter, curr)
        _, gift_w = wallet.wallet_keys(curr)
        claw = min(max(ref.reward - ref.consumed, 0), gift_bal)
        if claw > 0:
            await wallet.change(session, inviter, gift_w, -claw, "revoke", f"ref:{invitee_id}")
    ref.clawed_back = claw
    await session.flush()
    return RewardResult(ref.inviter_id, claw, currency=curr)


async def consume(session: AsyncSession, inviter_id: int, amount: int, currency: str = "TMN") -> None:
    """Mark `amount` of gift balance as spent, oldest referral rewards of matching currency first."""
    refs = (
        await session.scalars(
            select(Referral)
            .where(
                Referral.inviter_id == inviter_id,
                Referral.status == ReferralStatus.SUCCESS,
                Referral.currency == currency,
            )
            .order_by(Referral.id)
        )
    ).all()
    for ref in refs:
        if amount <= 0:
            break
        free = ref.reward - ref.consumed
        if free <= 0:
            continue
        take = min(free, amount)
        ref.consumed += take
        amount -= take
    await session.flush()


async def unconsume(session: AsyncSession, inviter_id: int, amount: int, currency: str = "TMN") -> None:
    """Reverse of consume (used on refunds), newest first."""
    refs = (
        await session.scalars(
            select(Referral)
            .where(
                Referral.inviter_id == inviter_id,
                Referral.status == ReferralStatus.SUCCESS,
                Referral.currency == currency,
            )
            .order_by(Referral.id.desc())
        )
    ).all()
    for ref in refs:
        if amount <= 0:
            break
        take = min(ref.consumed, amount)
        ref.consumed -= take
        amount -= take
    await session.flush()


@dataclass
class ReferralStats:
    invited: int
    successful: int
    earned: int
    earned_usd_cents: int = 0


async def stats(session: AsyncSession, inviter_id: int) -> ReferralStats:
    refs = (await session.scalars(select(Referral).where(Referral.inviter_id == inviter_id))).all()
    successful = sum(1 for r in refs if r.status == ReferralStatus.SUCCESS)
    earned_tmn = sum(
        r.reward - r.clawed_back
        for r in refs
        if r.status in (ReferralStatus.SUCCESS, ReferralStatus.REVOKED) and (r.currency or "TMN") == "TMN"
    )
    earned_usd = sum(
        r.reward - r.clawed_back
        for r in refs
        if r.status in (ReferralStatus.SUCCESS, ReferralStatus.REVOKED) and r.currency == "USD"
    )
    return ReferralStats(invited=len(refs), successful=successful, earned=earned_tmn, earned_usd_cents=earned_usd)
