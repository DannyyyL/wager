import asyncio
import json
import time
from pathlib import Path
from uuid import uuid4
from mcp.server.fastmcp import FastMCP
from . import bettors, oracles
from .models import Option
from .config import seed
from .db import database,now
from .evolution import evolve
from .lenses import gather
from .math_engine import weight, consensus, score, settle_pool

mcp = FastMCP("Wager")
HINTS = {"PROCEED":"Execute the leading option.","DIAGNOSE":"Test the cheapest observation separating the opposing claims.",
    "ASK_HUMAN_OR_EXPLORE":"Gather evidence or ask the user.","PROCEED_CAUTIOUSLY":"Verify the leading assumption early."}


def initialize(path=None):
    with database(path) as db:
        seed(db)
        db.execute("""UPDATE markets SET status='voided',resolution_evidence='TTL expired',resolved_at=?
            WHERE status='open' AND julianday(created_at)+ttl_hours/24.0 <= julianday('now')""",(now(),))


def active(path=None):
    with database(path) as db:
        return list(map(dict,db.execute("SELECT * FROM bettors WHERE status='active' ORDER BY id")))


def record(path,question,options,domain,root,oracle,bids,elapsed):
    if not bids:
        raise ValueError("No valid predictions received")
    market = "mkt_"+uuid4().hex
    with database(path) as db:
        db.execute("BEGIN IMMEDIATE")
        weights, fractions, forecasts, claims = [],[],[],[]
        stamp = now()
        db.execute("""INSERT INTO markets(id,question,options_json,domain,workspace_path,oracle_json,created_at)
            VALUES(?,?,?,?,?,?,?)""",(market,question,json.dumps(options),domain,str(root),json.dumps(oracle),stamp))
        for bid in bids:
            b = db.execute("SELECT * FROM bettors WHERE id=? AND status='active'",(bid["bettor_id"],)).fetchone()
            if b is None:
                continue
            d = db.execute("SELECT bankroll,settled_count FROM bettor_domains WHERE bettor_id=? AND domain=?",(b["id"],domain)).fetchone()
            balance,count = d or (b["initial_bankroll"],0)
            w = weight(b["bankroll"],balance,count)
            p,r = bid["probs"],bid["stake_fraction"]
            weights.append(w)
            fractions.append(r)
            forecasts.append(p)
            pick = max(p,key=p.get)
            claims.append(dict(bettor=b["id"],bankroll=b["bankroll"],top_pick=pick,prob=p[pick],falsifiable_claim=bid["falsifiable_claim"]))
            db.execute("""INSERT INTO bets(market_id,bettor_id,probs_json,stake_fraction,global_stake,domain_stake,
                effective_weight,falsifiable_claim,latency_ms,cost_usd,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (market,b["id"],json.dumps(p),r,b["bankroll"]*r,balance*r,w,bid["falsifiable_claim"],bid["latency_ms"],bid["cost_usd"],stamp))
        if not forecasts:
            raise ValueError("All participating bettors retired during prediction")
        odds,h,j,action = consensus(forecasts,weights,fractions)
        opposing = {}
        for claim in sorted(claims,key=lambda c:-c["bankroll"]):
            opposing.setdefault(claim["top_pick"],claim)
        result = dict(market_id=market,recommended_action=action,consensus_probs=odds,next_step_hint=HINTS[action],
            dissent_brief=list(opposing.values())[:2],metrics=dict(consensus_entropy=h,weighted_jsd=j,active_bettors=len(forecasts),
            total_cost_usd=sum(b["cost_usd"] for b in bids),total_tokens=sum(b.get("tokens",0) for b in bids),wall_time_ms=elapsed))
        db.execute("UPDATE markets SET consensus_json=? WHERE id=?",(json.dumps(result),market))
    return result


@mcp.tool()
async def wager_open(question:str,options:list[Option],workspace_path:str,domain:str="general",focus_files:list[str]|None=None,
                     error_context:str="",oracle:dict|None=None)->dict:
    """Collect isolated forecasts for a mutually exclusive decision."""
    start = time.monotonic()
    if len(options)<2 or len({o.id for o in options})!=len(options):
        raise ValueError("Provide at least two unique options")
    root = Path(workspace_path).resolve(strict=True)
    if oracle and oracle["type"]=="git_diff_path":
        oracle = dict(oracle,base_commit=oracles.revision(root,oracle.get("base_commit","HEAD")))
    opts = [o.model_dump() for o in options]
    contexts = await gather(root,question,opts,focus_files or [],error_context)
    bids = await bettors.fanout(active(),question,opts,contexts)
    return record(None,question,opts,domain,root,oracle,bids,round(1000*(time.monotonic()-start)))


def get_open(db,market_id):
    row = db.execute("SELECT * FROM markets WHERE id=? AND status='open'",(market_id,)).fetchone()
    if row is None:
        raise ValueError("Market is missing or already closed")
    return row


def settle(path,market_id,winner,evidence):
    with database(path) as db:
        db.execute("BEGIN IMMEDIATE")
        m = get_open(db,market_id)
        odds = json.loads(m["consensus_json"])["consensus_probs"]
        market_score = score(odds, winner)[0]
        bets = db.execute("SELECT * FROM bets WHERE market_id=?", (market_id,)).fetchall()
        brier_scores = [score(json.loads(bet["probs_json"]), winner)[0] for bet in bets]
        global_returns = settle_pool(brier_scores, [b["global_stake"] for b in bets], len(odds))
        domain_returns = settle_pool(brier_scores, [b["domain_stake"] for b in bets], len(odds))
        payouts = []
        for bet, bs, r, domain_r in zip(bets, brier_scores, global_returns, domain_returns, strict=True):
            bid = bet["bettor_id"]
            pnl = bet["global_stake"] * r
            dp = bet["domain_stake"] * domain_r
            b = db.execute("SELECT bankroll,initial_bankroll FROM bettors WHERE id=?",(bid,)).fetchone()
            db.execute("INSERT OR IGNORE INTO bettor_domains(bettor_id,domain,bankroll) VALUES(?,?,?)",(bid,m["domain"],b[1]))
            balance = max(0,b[0]+pnl)
            db.execute("UPDATE bettors SET bankroll=?,settled_count=settled_count+1,cumulative_brier=cumulative_brier+? WHERE id=?",(balance,bs,bid))
            db.execute("""UPDATE bettor_domains SET bankroll=max(0,bankroll+?),settled_count=settled_count+1,
                cumulative_brier=cumulative_brier+? WHERE bettor_id=? AND domain=?""",(dp,bs,bid,m["domain"]))
            db.execute("UPDATE bets SET brier_score=?,return_multiplier=?,global_pnl=?,domain_pnl=? WHERE id=?",(bs,r,pnl,dp,bet["id"]))
            db.execute("INSERT INTO bankroll_history VALUES(NULL,?,?,?,?)",(bid,market_id,balance,now()))
            payouts.append(dict(bettor=bid,brier=bs,pnl=pnl,new_bankroll=balance))
        db.execute("UPDATE markets SET status='resolved',winning_option=?,resolution_evidence=?,resolved_at=? WHERE id=?",(winner,evidence,now(),market_id))
        return dict(market_id=market_id,winning_option=winner,market_brier_score=market_score,payouts=payouts,evolution_events=evolve(db))


@mcp.tool()
def wager_resolve(market_id:str,winning_option:str|None=None,evidence:str="",auto_detect:bool=False)->dict:
    """Settle once against an observed outcome or attached oracle."""
    if auto_detect:
        with database() as db:
            m = get_open(db,market_id)
            winning_option,evidence = oracles.detect(m,json.loads(m["options_json"]),json.loads(m["oracle_json"]) or {})
    return settle(None,market_id,winning_option,evidence)


@mcp.tool()
def wager_void(market_id:str,reason:str="Abandoned")->dict:
    """Close an open market without payouts."""
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        get_open(db,market_id)
        db.execute("UPDATE markets SET status='voided',resolution_evidence=?,resolved_at=? WHERE id=?",(reason,now(),market_id))
    return dict(market_id=market_id,status="voided")


def calibration(samples):
    bins = {}
    for p,winner in samples:
        pick = max(p,key=p.get)
        confidence = p[pick]
        bucket = bins.setdefault(min(9,int(confidence*10)),[0,0,0])
        bucket[0]+=1
        bucket[1]+=confidence
        bucket[2]+=pick==winner
    return [dict(count=n,confidence=c/n,accuracy=a/n) for _,(n,c,a) in sorted(bins.items())]


@mcp.tool()
def wager_roster()->dict:
    """Read leaderboard, domain balances, calibration and lineage."""
    with database() as db:
        rows = list(map(dict,db.execute("SELECT *,cumulative_brier/nullif(settled_count,0) AS average_brier FROM bettors ORDER BY bankroll DESC")))
        for b in rows:
            b["domains"] = list(map(dict,db.execute("SELECT * FROM bettor_domains WHERE bettor_id=?",(b["id"],))))
            b["calibration"] = calibration((json.loads(p),w) for p,w in db.execute("""SELECT probs_json,winning_option FROM bets
                JOIN markets ON markets.id=bets.market_id WHERE bettor_id=? AND status='resolved'""",(b["id"],)))
        return dict(bettors=rows,evolution_events=list(map(dict,db.execute("SELECT * FROM evolution_events ORDER BY id DESC"))))


@mcp.resource("wager://roster")
def roster_resource()->str:
    return json.dumps(wager_roster())
