import json

from contextlib import nullcontext

import pytest

from wager import bettors, cli
from wager.config import seed, write_config
from wager.db import database
from wager.evolution import evolve


def test_v1_upgrade_preserves_existing_data(tmp_path, offline):
    path = tmp_path / "legacy.db"
    with database(path) as db:
        seed(db)
        db.execute("UPDATE bettors SET bankroll=413, settled_count=7")
        db.execute("ALTER TABLE bettors DROP COLUMN api_base")
        db.execute("PRAGMA user_version=1")
    for _ in range(2):
        with database(path) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 2
            assert tuple(db.execute("SELECT bankroll,settled_count,api_base FROM bettors LIMIT 1").fetchone()) == (413, 7, None)


def test_think_blocks_before_fenced_answer():
    draft = dict(probs={"A": .99, "B": .01}, stake_fraction=.2, falsifiable_claim="draft")
    final = dict(draft, falsifiable_claim="final")
    content = "<think>\n" + json.dumps(draft) + "\n</think><think>{}</think>\n```json\n" + json.dumps(final) + "\n```"
    assert bettors.parse_bet(content).falsifiable_claim == "final"


@pytest.mark.parametrize("key", [None, "custom-key"])
async def test_local_routing_and_endpoint_breaker(offline, monkeypatch, key):
    if key:
        monkeypatch.setenv("WAGER_LOCAL_API_KEY", key)
    else:
        monkeypatch.delenv("WAGER_LOCAL_API_KEY", raising=False)
    monkeypatch.setattr(bettors, "_retry_at", {})
    down = "http://localhost:1234/v1"
    up = "http://192.168.1.8:8080/v1"
    calls = []
    complete = bettors.completion

    async def routed(**kwargs):
        base = kwargs.get("api_base")
        calls.append((kwargs["model"], base))
        if base:
            assert kwargs["api_key"] == (key or "lm-studio")
        else:
            assert "api_base" not in kwargs and "api_key" not in kwargs
        if base == down:
            raise ConnectionRefusedError()
        return await complete(**kwargs)

    monkeypatch.setattr(bettors, "completion", routed)
    primary, backup = "openai/local-model", "openrouter/backup"
    bettor = dict(id="test", model=primary, fallback_model=backup, temperature=.1,
                  lenses_json="[]", system_prompt="p")
    for base in (down, down + "/", up):
        bid = await bettors.predict(dict(bettor, api_base=base), "q", [{"id":"A"},{"id":"B"}], {})
        assert bid
    assert calls == [(primary, down), (backup, None), (backup, None), (primary, up)]


def test_probe_seed_and_inherit(offline, monkeypatch, capsys):
    base = "http://localhost:1234/v1"
    path = write_config()
    original = path.read_text()
    path.write_text(original.replace("[[bettors]]", f'[[bettors]]\napi_base = "{base}"'))
    urls = []
    def probe(request, timeout):
        urls.append(request if isinstance(request, str) else request.full_url)
        return nullcontext()
    monkeypatch.setattr(cli.urllib.request, "urlopen", probe)
    cli.init()
    assert urls.count(base + "/models") == 1
    assert f"{base} reachable" in capsys.readouterr().out
    with database() as db:
        db.execute("UPDATE bettors SET bankroll=100,settled_count=5 WHERE id='minimalist-g1'")
        event, = evolve(db)
        child = event["spawned_bettor_id"]
        assert db.execute("SELECT api_base FROM bettors WHERE id=?", (child,)).fetchone()[0] == base
        path.write_text(original)
        seed(db)
        assert db.execute("SELECT api_base FROM bettors WHERE id='minimalist-g1'").fetchone()[0] is None
