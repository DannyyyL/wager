import subprocess
import sys
import pytest
from wager.server import initialize,wager_open,wager_resolve,Option
from wager.db import database


async def test_oracles_and_ttl(tmp_path,offline):
    def git(*args):
        subprocess.run(["git","-C",str(tmp_path),"-c","user.name=T","-c","user.email=t@example.invalid",*args],check=True)
    git("init","-q")
    (tmp_path/"tracked").write_text("old")
    git("add","tracked")
    git("commit","-qm","base")
    initialize()
    opts = [Option(id="A",label="first",path_glob="tracked"),Option(id="B",label="second",path_glob="other")]
    async def opened(oracle):
        return (await wager_open("Where?",opts,str(tmp_path),oracle=oracle))["market_id"]
    market = await opened(dict(type="git_diff_path",base_commit="HEAD"))
    with pytest.raises(ValueError):
        wager_resolve(market,auto_detect=True)
    (tmp_path/"tracked").write_text("new")
    git("commit","-qam","fix")
    assert wager_resolve(market,auto_detect=True)["winning_option"]=="A"
    market = await opened(dict(type="command_exit",command=[sys.executable,"-c","raise SystemExit(1)"],success_option="A",failure_option="B"))
    assert wager_resolve(market,auto_detect=True)["winning_option"]=="B"
    market = await opened(None)
    with database() as db:
        db.execute("UPDATE markets SET created_at='2000-01-01' WHERE id=?",(market,))
    initialize()
    with database() as db:
        assert db.execute("SELECT status FROM markets WHERE id=?",(market,)).fetchone()[0]=="voided"
