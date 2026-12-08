from random import Random
import pytest
from wager.math_engine import *


def test_returns():
    assert score({"a":.95,"b":.05},"b")[1] == pytest.approx(-2.61)
    assert score({"a":.9,"b":.1},"a")[1] == pytest.approx(.96)
    for k in range(2, 20):
        assert score(dict.fromkeys(range(k),1/k),0)[1] == pytest.approx(0)
    rng = Random(1)
    outcomes = [rng.random() < .7 for _ in range(500)]
    def total(p):
        return sum(score({True:p,False:1-p},y)[1] for y in outcomes)
    assert total(.7) > max(total(.5),total(.95))


def test_pool():
    a,b = normalize({"a":1,"b":0}), normalize({"a":0,"b":1})
    assert consensus([a,b],[1,1],[0,0])[3] == "DIAGNOSE"
    assert consensus([a,a],[1,1],[.2,.1])[3] == "PROCEED"
    assert weight(100,200,5) == 150


def test_geometric_pool_and_linear_jsd():
    forecasts = [{"a": .6, "b": .4}, {"a": .95, "b": .05}]
    odds, h, jsd, action = consensus(forecasts, [2, 1], [.1, .2])
    linear = {"a": .775, "b": .225}
    a, b = (.6 * .95)**.5, (.4 * .05)**.5
    assert odds["a"] == pytest.approx(a / (a + b))
    assert odds["a"] > linear["a"]
    assert h == pytest.approx(entropy(odds))
    assert jsd == pytest.approx(entropy(linear) - sum(map(entropy, forecasts)) / 2)
    assert jsd >= 0 and action == "PROCEED"
    opposing = [{"a": .99, "b": .01}, {"a": .01, "b": .99}]
    assert consensus(opposing, [0, 0], [0, 0])[2] >= .20
    assert consensus(opposing, [0, 0], [0, 0])[3] == "DIAGNOSE"


def test_pool_budget_and_abstention():
    scores = [.1, .7, 1.4, .5]
    stakes = [170, 25, 90, 0]
    returns = settle_pool(scores, stakes, 3)
    assert abs(sum(s*r for s,r in zip(stakes, returns))) < 1e-9
    assert returns[0] > 0 > returns[2] and returns[3] == 0
    assert settle_pool([.125, 1], [1, 0], 2) == [1.5, 0]
    assert settle_pool(scores, [0]*4, 3) == [0]*4


def test_crowd_relative_calibration_over_300_markets():
    rng = Random(42)
    balances = [1000.] * 3
    for _ in range(300):
        truth = rng.choice([.25, .75])
        reports = [truth, .98 if truth > .5 else .02, rng.uniform(.05, .95)]
        outcome = rng.random() < truth
        scores = [score({True: p, False: 1-p}, outcome)[0] for p in reports]
        stakes = [.04*b for b in balances]
        returns = settle_pool(scores, stakes, 2)
        balances = [b+s*r for b,s,r in zip(balances, stakes, returns)]
        assert sum(balances) == pytest.approx(3000, abs=1e-9)
    honest, overconfident, noisy = balances
    assert honest > 1000 > max(overconfident, noisy)
