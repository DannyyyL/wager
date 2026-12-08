import asyncio
from wager.bettors import predict
from wager.db import database
from wager.server import initialize
from wager.ui.app import snapshot


async def test_provider_timeout(monkeypatch,capsys):
    async def delayed(**kwargs):
        assert kwargs["timeout"] == .01
        await asyncio.sleep(1)
    monkeypatch.setenv("WAGER_TIMEOUT_SECONDS",".01")
    monkeypatch.setattr("wager.bettors.completion",delayed)
    b = dict(id="slow",model="mock",fallback_model=None,temperature=.1,lenses_json="[]",system_prompt="p")
    assert await predict(b,"q",[{"id":"A"},{"id":"B"}],{}) is None
    captured = capsys.readouterr()
    assert "TimeoutError" in captured.err and "slow" in captured.err and not captured.out


def test_null_consensus_snapshot(offline):
    initialize()
    with database() as db:
        for status in ("open","resolved"):
            db.execute("""INSERT INTO markets(id,question,options_json,status,created_at)
                       VALUES(?, 'question', '[]', ?, 't')""",(status,status))
        data = snapshot(db)
        assert data["markets"] == [] and data["calibration"] == []


async def test_ollama_refusal_skips_next_local_call(offline, monkeypatch):
    from wager import bettors
    monkeypatch.setattr(bettors, "_retry_at", {})
    complete = bettors.completion
    calls = []

    async def unavailable(**kwargs):
        calls.append(kwargs["model"])
        if kwargs["model"].startswith("ollama/"):
            raise ConnectionRefusedError("localhost")
        return await complete(**kwargs)

    monkeypatch.setattr(bettors, "completion", unavailable)
    bettor = dict(id="local", model="ollama/one", fallback_model="openrouter/backup",
                  temperature=.2, lenses_json="[]", system_prompt="p")
    for name in ("ollama/one", "ollama/two"):
        bettor["model"] = name
        assert await bettors.predict(bettor, "q", [{"id":"A"},{"id":"B"}], {})
    assert calls == ["ollama/one", "openrouter/backup", "openrouter/backup"]
