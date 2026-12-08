import pytest
from wager.server import *


async def test_flow(tmp_path,offline):
    initialize()
    args = dict(question="cause?",workspace_path=str(tmp_path),options=[Option(id=k,label=k) for k in "AB"])
    market = await wager_open(**args)
    result = wager_resolve(market["market_id"],"A","tests")
    assert len(result["payouts"])==5
    assert all(b["bankroll"] == pytest.approx(1000) for b in wager_roster()["bettors"])
    with pytest.raises(ValueError):
        wager_resolve(market["market_id"],"B")
    other = await wager_open(**args)
    assert wager_void(other["market_id"])["status"]=="voided"


def test_global_and_domain_settlement_use_own_stakes(offline, tmp_path):
    initialize()
    first, second = active()[:2]
    with database() as db:
        db.execute("INSERT INTO bettor_domains(bettor_id,domain,bankroll) VALUES(?,'debugging',3000)",
                   (first["id"],))
    bids = [dict(bettor_id=b["id"], probs={"A": p, "B": 1-p}, stake_fraction=.1,
                 falsifiable_claim="Test A", latency_ms=1, cost_usd=0)
            for b, p in [(first, .75), (second, .25)]]
    m = record(None, "Cause?", [{"id": k} for k in "AB"], "debugging", tmp_path, None, bids, 0)
    wager_resolve(m["market_id"], "A")
    with database() as db:
        values = db.execute("""
            SELECT return_multiplier, global_pnl, domain_pnl, b.bankroll, d.bankroll
            FROM bets JOIN bettors b ON bets.bettor_id=b.id
            JOIN bettor_domains d ON b.id=d.bettor_id AND d.domain='debugging'
            WHERE market_id=? ORDER BY bets.id
        """, (m["market_id"],)).fetchall()
    assert tuple(values[0]) == pytest.approx((2, 200, 300, 1200, 3300))
    assert tuple(values[1]) == pytest.approx((-2, -200, -300, 800, 700))
