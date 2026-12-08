import asyncio
import json
from pathlib import Path
from fastapi import FastAPI,WebSocket,WebSocketDisconnect
from fastapi.responses import FileResponse
from ..db import database
from ..server import wager_roster,calibration

app = FastAPI()


@app.get("/")
def dashboard():
    return FileResponse(Path(__file__).parent/"static/index.html")


def snapshot(db):
    data = wager_roster()
    data["history"] = list(map(dict,db.execute("SELECT * FROM bankroll_history ORDER BY id")))
    markets = []
    for m in db.execute("SELECT * FROM markets WHERE consensus_json IS NOT NULL ORDER BY created_at DESC LIMIT 40"):
        markets.append(dict(question=m["question"],status=m["status"],winner=m["winning_option"],
            consensus=json.loads(m["consensus_json"]),payouts=list(map(dict,db.execute(
                "SELECT bettor_id,global_pnl FROM bets WHERE market_id=? AND global_pnl IS NOT NULL",(m["id"],))))))
    data["markets"] = markets
    data["calibration"] = calibration((json.loads(c)["consensus_probs"],w) for c,w in db.execute(
        "SELECT consensus_json,winning_option FROM markets WHERE status='resolved' AND consensus_json IS NOT NULL"))
    return data


@app.websocket("/ws")
async def updates(ws:WebSocket):
    await ws.accept()
    with database() as db:
        last = None
        try:
            while True:
                version = db.execute("PRAGMA data_version").fetchone()[0]
                if version!=last:
                    await ws.send_json(snapshot(db))
                    last = version
                try:
                    event = await asyncio.wait_for(ws.receive(),1)
                    if event["type"]=="websocket.disconnect":
                        return
                except asyncio.TimeoutError:
                    continue
        except WebSocketDisconnect:
            return
