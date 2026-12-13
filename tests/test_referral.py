from bot.db.models import Referral, ReferralStatus
from bot.services import referral, settings, wallet
from sqlalchemy import select


async def _invite(session, make_user, inviter, invitee_id):
    invitee = await make_user(invitee_id)
    assert await referral.register(session, invitee, inviter.id)
    return invitee


async def test_reward_on_verified(session, make_user):
    a = await make_user(1)
    b = await _invite(session, make_user, a, 2)
    r = await referral.on_verified(session, b)
    assert r and r.amount == 30_000
    assert a.gift_balance == 30_000
    # second verification does nothing
    assert await referral.on_verified(session, b) is None
    assert a.gift_balance == 30_000


async def test_self_invite_and_double_invite(session, make_user):
    a = await make_user(1)
    assert not await referral.register(session, a, a.id)
    b = await _invite(session, make_user, a, 2)
    assert not await referral.register(session, b, a.id)
    assert not await referral.register(session, await make_user(3), 999)  # unknown inviter


async def test_cap(session, make_user):
    await settings.set_(session, "referral_cap", "2")
    a = await make_user(1)
    for i in range(2, 5):
        b = await _invite(session, make_user, a, i)
        await referral.on_verified(session, b)
    assert a.gift_balance == 60_000
    last = await session.scalar(select(Referral).where(Referral.invitee_id == 4))
    assert last.status == ReferralStatus.NO_REWARD


async def test_revoke_unspent_claws_back(session, make_user):
    a = await make_user(1)
    b = await _invite(session, make_user, a, 2)
    await referral.on_verified(session, b)
    r = await referral.revoke(session, b.id)
    assert r.amount == 30_000 and a.gift_balance == 0


async def test_revoke_after_spent_no_clawback(session, make_user):
    a = await make_user(1)
    b = await _invite(session, make_user, a, 2)
    await referral.on_verified(session, b)
    await wallet.spend_gift(session, a, 30_000, "order:1")
    r = await referral.revoke(session, b.id)
    assert r.amount == 0 and a.gift_balance == 0


async def test_revoke_partially_spent(session, make_user):
    a = await make_user(1)
    b = await _invite(session, make_user, a, 2)
    await referral.on_verified(session, b)
    await wallet.spend_gift(session, a, 10_000, "order:1")
    r = await referral.revoke(session, b.id)
    assert r.amount == 20_000 and a.gift_balance == 0


async def test_revoked_slot_not_freed_and_no_double_reward(session, make_user):
    await settings.set_(session, "referral_cap", "1")
    a = await make_user(1)
    b = await _invite(session, make_user, a, 2)
    await referral.on_verified(session, b)
    await referral.revoke(session, b.id)
    c = await _invite(session, make_user, a, 3)
    assert await referral.on_verified(session, c) is None
    assert await referral.on_verified(session, b) is None  # came back: no reward again
    assert a.gift_balance == 0


async def test_refund_unconsumes(session, make_user):
    a = await make_user(1)
    b = await _invite(session, make_user, a, 2)
    await referral.on_verified(session, b)
    await wallet.spend_gift(session, a, 30_000, "order:1")
    await wallet.refund_gift(session, a, 30_000, "order:1")
    r = await referral.revoke(session, b.id)
    assert r.amount == 30_000 and a.gift_balance == 0


async def test_stats(session, make_user):
    a = await make_user(1)
    b = await _invite(session, make_user, a, 2)
    await _invite(session, make_user, a, 3)
    await referral.on_verified(session, b)
    s = await referral.stats(session, a.id)
    assert (s.invited, s.successful, s.earned) == (2, 1, 30_000)


async def test_min_invites_threshold_locks_and_unlocks_gift_spending(session, make_user, make_product):
    from bot.services import orders

    await settings.set_(session, "referral_min_invites", "3")
    inviter = await make_user(50, cash=0)
    prod = await make_product(price=100_000, gift_allowed=True)

    # 2 active referrals -> 60,000 gift balance, but locked (< 3)
    u2 = await _invite(session, make_user, inviter, 51)
    u3 = await _invite(session, make_user, inviter, 52)
    await referral.on_verified(session, u2)
    await referral.on_verified(session, u3)
    assert inviter.gift_balance == 60_000

    eligible, active, min_req = await referral.gift_eligibility(session, inviter.id)
    assert (eligible, active, min_req) == (False, 2, 3)

    o1 = await orders.create_draft(session, inviter, prod, 1)
    await orders.pay(session, inviter, o1, gift_allowed=True)
    assert o1.paid_gift == 0 and o1.card_due == 100_000
    assert inviter.gift_balance == 60_000
    await orders.cancel(session, o1)

    # 3rd active referral -> unlocked!
    u4 = await _invite(session, make_user, inviter, 53)
    await referral.on_verified(session, u4)
    assert inviter.gift_balance == 90_000

    eligible, active, min_req = await referral.gift_eligibility(session, inviter.id)
    assert (eligible, active, min_req) == (True, 3, 3)

    # Spend 40,000 of gift balance on a 40,000 product
    prod_small = await make_product(price=40_000, gift_allowed=True)
    o2 = await orders.create_draft(session, inviter, prod_small, 1)
    await orders.pay(session, inviter, o2, gift_allowed=True)
    assert o2.paid_gift == 40_000 and o2.card_due == 0
    assert inviter.gift_balance == 50_000

    # If one invitee leaves, active count drops back to 2 -> remaining gift balance locks again
    await referral.revoke(session, u4.id)
    eligible, active, min_req = await referral.gift_eligibility(session, inviter.id)
    assert (eligible, active, min_req) == (False, 2, 3)
    assert inviter.gift_balance == 20_000

    o3 = await orders.create_draft(session, inviter, prod_small, 1)
    await orders.pay(session, inviter, o3, gift_allowed=True)
    assert o3.paid_gift == 0 and o3.card_due == 40_000
    assert inviter.gift_balance == 20_000
