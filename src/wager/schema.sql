CREATE TABLE IF NOT EXISTS bettors (
    id TEXT PRIMARY KEY,                 -- e.g. 'historian-g1'
    name TEXT NOT NULL,
    model TEXT NOT NULL,                 -- LiteLLM model string, e.g. 'openrouter/google/gemini-2.5-flash'
    api_base TEXT,
    fallback_model TEXT,                 -- Optional OpenRouter fallback if primary (e.g. Ollama) is offline
    lenses_json TEXT NOT NULL,           -- JSON list: ["git_history"]
    system_prompt TEXT NOT NULL,
    temperature REAL NOT NULL DEFAULT 0.2,
    bankroll REAL NOT NULL DEFAULT 1000.0,
    initial_bankroll REAL NOT NULL DEFAULT 1000.0,
    settled_count INTEGER NOT NULL DEFAULT 0,
    cumulative_brier REAL NOT NULL DEFAULT 0.0,
    generation INTEGER NOT NULL DEFAULT 1,
    parent_id TEXT,
    status TEXT NOT NULL DEFAULT 'active', -- 'active' | 'bankrupt' | 'retired'
    created_at TEXT NOT NULL,
    bankrupt_at TEXT
);

CREATE TABLE IF NOT EXISTS bettor_domains (
    bettor_id TEXT NOT NULL REFERENCES bettors(id),
    domain TEXT NOT NULL,
    bankroll REAL NOT NULL DEFAULT 1000.0,
    settled_count INTEGER NOT NULL DEFAULT 0,
    cumulative_brier REAL NOT NULL DEFAULT 0.0,
    PRIMARY KEY (bettor_id, domain)
);

CREATE TABLE IF NOT EXISTS markets (
    id TEXT PRIMARY KEY,                 -- UUID short or 'mkt_0001'
    question TEXT NOT NULL,
    options_json TEXT NOT NULL,          -- JSON list of {"id": "A", "label": "...", "path_glob": "..."}
    domain TEXT NOT NULL DEFAULT 'general',
    workspace_path TEXT,
    context_summary TEXT,
    oracle_json TEXT,                    -- Optional auto-resolution spec
    status TEXT NOT NULL DEFAULT 'open', -- 'open' | 'resolved' | 'voided'
    consensus_json TEXT,                 -- Computed market odds + JSD + entropy + action
    winning_option TEXT,
    resolution_evidence TEXT,
    ttl_hours INTEGER NOT NULL DEFAULT 24,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS bets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    market_id TEXT NOT NULL REFERENCES markets(id),
    bettor_id TEXT NOT NULL REFERENCES bettors(id),
    probs_json TEXT NOT NULL,            -- Clamped & normalized {"A": 0.72, "B": 0.28}
    stake_fraction REAL NOT NULL,
    global_stake REAL NOT NULL,
    domain_stake REAL NOT NULL,
    effective_weight REAL NOT NULL,
    falsifiable_claim TEXT NOT NULL,
    latency_ms INTEGER,
    cost_usd REAL DEFAULT 0.0,
    brier_score REAL,                    -- Populated on resolution
    return_multiplier REAL,              -- Populated on resolution
    global_pnl REAL,                     -- Populated on resolution
    domain_pnl REAL,                     -- Populated on resolution
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bankroll_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bettor_id TEXT NOT NULL REFERENCES bettors(id),
    market_id TEXT REFERENCES markets(id),
    bankroll_after REAL NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evolution_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bankrupt_bettor_id TEXT NOT NULL,
    parent_bettor_id TEXT NOT NULL,
    spawned_bettor_id TEXT NOT NULL,
    mutation_summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);

