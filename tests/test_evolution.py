import json
from wager.db import database
from wager.evolution import evolve


def test_grace_and_respawn(tmp_path):
    with database(tmp_path/"db") as db:
        for name,balance in [("poor",140),("rich",2000)]:
            db.execute("""INSERT INTO bettors(id,name,model,lenses_json,system_prompt,created_at,bankroll,settled_count)
                VALUES(?,?,'m','[]','p','t',?,4)""",(name,name,balance))
        assert not evolve(db)
        db.execute("UPDATE bettors SET settled_count=5")
        child = evolve(db)[0]["spawned_bettor_id"]
        assert tuple(db.execute("SELECT bankroll,parent_id,generation FROM bettors WHERE id=?",(child,)).fetchone()) == (1000,"rich",2)


def test_sibling_mutations(tmp_path):
    with database(tmp_path/"mutants") as db:
        for name,balance in [("leader",2000),("other",1000),("failed1",100),("failed2",90),("failed3",80)]:
            lenses = ["repo_map","error_diff"] if name=="leader" else ["error_diff"]
            db.execute("""INSERT INTO bettors(id,name,model,lenses_json,system_prompt,temperature,
                created_at,bankroll,settled_count) VALUES(?,?,'m',?,'prior',0.7,'t',?,5)""",
                (name,name,json.dumps(lenses),balance))
        assert len(evolve(db))==3
        live = db.execute("SELECT * FROM bettors WHERE status='active'").fetchall()
        assert len({(b["model"],frozenset(json.loads(b["lenses_json"]))) for b in live})==len(live)
        children = [b for b in live if b["parent_id"]]
        assert len({b["system_prompt"] for b in children})==3
        assert all(.05 <= b["temperature"] < .7 for b in children)
