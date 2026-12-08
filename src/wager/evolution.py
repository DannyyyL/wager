import json
from itertools import combinations
from statistics import median
from .lenses import COLLECTORS

PRIORS = (
    "Start with base rates, then update on evidence specific to this case.",
    "Look for an observation that would falsify the most popular explanation.",
    "Trace the earliest violated invariant before reasoning about downstream symptoms.",
    "Compare each hypothesis against the simplest alternative explanation.",
    "Ask which prediction would change most after a cheap diagnostic test.",
)

from uuid import uuid4
from .db import now


def evolve(db):
    active = db.execute("SELECT * FROM bettors WHERE status='active' ORDER BY bankroll DESC,id").fetchall()
    failed = [b for b in active if b["bankroll"] < 150 and b["settled_count"] >= 5]
    survivors = [b for b in active if b not in failed]
    occupied = {(row["model"], frozenset(json.loads(row["lenses_json"]))) for row in survivors}
    sequence = db.execute("SELECT COUNT(*) FROM evolution_events").fetchone()[0]
    lens_sets = [frozenset(group) for size in range(1, len(COLLECTORS) + 1)
                 for group in combinations(sorted(COLLECTORS), size)]
    events = []
    for b in failed:
        parent = (survivors or active)[0]
        balance = min(1000, .75 * median(x["bankroll"] for x in survivors or active))
        generation = parent["generation"] + 1
        child = f"{parent['name']}-g{generation}-{uuid4().hex[:8]}"
        stamp = now()
        inherited = frozenset(json.loads(parent["lenses_json"]))
        candidates = [s for s in lens_sets if (parent["model"], s) not in occupied] or lens_sets
        alternatives = [s for s in candidates if s != inherited] or candidates
        lenses = alternatives[sequence % len(alternatives)]
        occupied.add((parent["model"], lenses))
        lens_json = json.dumps(sorted(lenses))
        prior = PRIORS[sequence % len(PRIORS)]
        jitter = (.08, -.12, .16, -.06, .11)[sequence % 5]
        temperature = round(min(.7, max(.05, parent["temperature"] + jitter)), 3)
        if temperature == parent["temperature"]:
            temperature = round(temperature - jitter, 3)
        mutation = f"{prior} Lenses: {lens_json}. Temperature: {temperature}."
        sequence += 1
        db.execute("UPDATE bettors SET status='bankrupt',bankrupt_at=? WHERE id=?", (stamp,b["id"]))
        db.execute("""INSERT INTO bettors(id,name,model,fallback_model,api_base,lenses_json,system_prompt,temperature,
            generation,parent_id,bankroll,initial_bankroll,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (child,parent["name"],parent["model"],parent["fallback_model"],parent["api_base"],lens_json,
             parent["system_prompt"]+" "+prior,temperature,generation,parent["id"],balance,balance,stamp))
        db.execute("INSERT INTO evolution_events VALUES(NULL,?,?,?,?,?)",(b["id"],parent["id"],child,mutation,stamp))
        events.append(dict(bankrupt_bettor_id=b["id"],parent_bettor_id=parent["id"],spawned_bettor_id=child,mutation_summary=mutation))
    return events
