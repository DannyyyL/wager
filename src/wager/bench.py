import json
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from .warmup import replay

from .server import calibration
from .db import database
from .math_engine import consensus, score


def metrics(rows):
    if not rows:
        return dict(markets=0)
    samples = [(r["probs"],r["winner"]) for r in rows]
    hits = [max(p,key=p.get)==w for p,w in samples]
    bins = calibration(samples)
    second = hits[len(rows)//2:]
    return dict(markets=len(rows),accuracy=sum(hits)/len(rows),second_half_accuracy=sum(second)/len(second),
        mean_brier=sum(score(p,w)[0] for p,w in samples)/len(rows),
        ece=sum(b["count"]*abs(b["confidence"]-b["accuracy"]) for b in bins)/len(rows),
        estimated_turns_saved=sum(r["diagnose"] and not h for r,h in zip(rows,hits)),
        usd_per_market=sum(r["cost"] for r in rows)/len(rows),tokens_per_market=sum(r["tokens"] for r in rows)/len(rows))


async def benchmark(repo,commits,out,frontier_turn_usd=None,module_root="", granularity="module"):
    out = Path(out)
    cache = out/"cache"
    cache.mkdir(parents=True,exist_ok=True)
    groups = {k:[] for k in ("single_generalist","unweighted","unweighted_log_odds","wager")}
    with TemporaryDirectory() as temp:
        shadow = Path(temp) / "shadow.db"
        records = await replay(repo, commits, shadow, cache, benchmark=True,
                               module_root=module_root, granularity=granularity)
        with database(shadow) as db:
            final_bankrolls = list(map(dict, db.execute(
                "SELECT id, bankroll, settled_count, status FROM bettors ORDER BY bankroll DESC, id")))
            evolution_events = list(map(dict, db.execute("SELECT * FROM evolution_events ORDER BY id")))
            founding_ids = {row[0] for row in db.execute("SELECT id FROM bettors WHERE parent_id IS NULL")}
    skipped_commits = []
    for commit,winner,market,bids in records:
        original = [b for b in bids if b["bettor_id"] in founding_ids]
        general = next((b for b in original if b["bettor_id"]=="generalist-g1"),None)
        if not general:
            print(f"Warning: skipping {commit}: generalist-g1 returned no valid prediction", file=sys.stderr)
            skipped_commits.append(commit)
            continue
        mean = {k:sum(b["probs"][k] for b in original)/len(original) for k in general["probs"]}

        uniform = [1.0] * len(original)
        log_odds, _, _, control_action = consensus([b["probs"] for b in original], uniform, uniform)
        actions = {"unweighted_log_odds": control_action, "wager": market["recommended_action"]}
        for name,p,used in [("single_generalist",general["probs"],[general]),("unweighted",mean,original),
                            ("unweighted_log_odds",log_odds,original), ("wager",market["consensus_probs"],bids)]:
            groups[name].append(dict(commit=commit,winner=winner,probs=p,diagnose=actions.get(name)=="DIAGNOSE",
                cost=market["metrics"]["total_cost_usd"] if name=="wager" else sum(b["cost_usd"] for b in used),
                tokens=market["metrics"]["total_tokens"] if name=="wager" else sum(b["tokens"] for b in used)))
    report = {name:metrics(rows) for name,rows in groups.items()}
    report["final_bankrolls"] = final_bankrolls
    report["evolution_events"] = evolution_events
    report["skipped_commits"] = skipped_commits
    report["frontier_turn_usd"] = frontier_turn_usd
    if frontier_turn_usd:
        report["wager_to_frontier_cost_ratio"] = report["wager"].get("usd_per_market",0)/frontier_turn_usd
    (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    return report
