from bot.services.rates import parse_nobitex, parse_wallex


def test_parse_nobitex():
    assert parse_nobitex({"status": "ok", "stats": {"usdt-rls": {"latest": "1050000"}}}) == 105000
    assert parse_nobitex({"status": "failed"}) is None


def test_parse_wallex():
    data = {"result": {"symbols": {"USDTTMN": {"stats": {"lastPrice": "105200.00"}}}}}
    assert parse_wallex(data) == 105200
    assert parse_wallex({}) is None
