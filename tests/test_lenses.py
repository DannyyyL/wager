import subprocess
import json
from types import SimpleNamespace as NS
import pytest
from wager.lenses import gather
from wager import bettors


async def test_isolation_and_repair(tmp_path,monkeypatch,capsys):
    subprocess.run(["git","init","-q",str(tmp_path)],check=True)
    (tmp_path/"a.py").write_text("from b import helper\ndef example(): return helper()")
    (tmp_path/"b.py").write_text("def helper(): return 1")
    opts = [{"id":"A"},{"id":"B"}]
    contexts = await gather(tmp_path,"q",opts,["a.py"],"private trace")
    assert "def helper" in contexts["repo_map"]
    assert "private trace" in contexts["error_diff"]
    monkeypatch.delenv("WAGER_TIMEOUT_SECONDS", raising=False)
    calls = []
    async def fake(**kw):
        calls.append(kw)
        assert "private trace" not in str(kw)
        value = "bad" if len(calls)==1 else json.dumps(dict(probs={"A":2,"B":0},stake_fraction=1,falsifiable_claim="Check A"))
        value = f"Forecast follows.\n```json\n{value}\n```\nEnd of report."
        assert kw["timeout"] == 30
        return NS(choices=[NS(message=NS(content=value))])
    monkeypatch.setattr(bettors,"completion",fake)
    b = dict(id="b",system_prompt="p",lenses_json='["minimalist"]',model="mock",fallback_model=None,temperature=.2)
    result = await bettors.predict(b,"q",opts,contexts)
    assert result["stake_fraction"]==.2 and result["probs"]["A"]==.99 and len(calls)==2
    captured = capsys.readouterr()
    assert "invalid prediction" in captured.err and not captured.out
