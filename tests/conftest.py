import json
from types import SimpleNamespace as NS
import pytest
from wager import bettors


@pytest.fixture
def offline(tmp_path,monkeypatch):
    monkeypatch.setenv("WAGER_DB_PATH",str(tmp_path/"w.db"))
    monkeypatch.setenv("WAGER_CONFIG_PATH",str(tmp_path/"config.toml"))
    async def fake(**kwargs):
        options = json.loads(kwargs["messages"][1]["content"])["options"]
        p = {o["id"]: (.8 if i==0 else .2/(len(options)-1)) for i,o in enumerate(options)}
        data = dict(probs=p,stake_fraction=.1,falsifiable_claim="A change to the other module disproves this.")
        return NS(choices=[NS(message=NS(content=json.dumps(data)))])
    monkeypatch.setattr(bettors,"completion",fake)
