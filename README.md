# Wager

**An internal prediction market as a coding agent's decision-making organ.**

When an AI coding agent hits an uncertain fork in the road (debugging root-cause triage, architecture choices, stuck fix loops, or risky refactors), **Wager** convenes a blind, local prediction market among 5 specialized bettors — each seeing a **different isolated context lens** (`git log`, repo map, recent diffs/errors, or a minimalist prior) and optionally running **different model families** (OpenRouter or local LM Studio / `llama-server` / Ollama).

Instead of multi-agent "debate" where the most eloquent persona wins forever, Wager gives bettors **skin in the game**:
* **Log-odds opinion pooling** weighted by earned global + domain-shrunk bankrolls.
* **Disagreement detection (Jensen-Shannon Divergence):** flags `DIAGNOSE` when wealthy bettors strongly disagree, returning their opposing falsifiable claims so the agent runs one cheap check before editing code.
* **Exact zero-sum crowd-relative Brier payouts:** you only earn credits by beating the *crowd*, not a coin flip.
* **Evolutionary bankruptcy:** chronically overconfident or weak bettors get liquidated and replaced by mutated descendants of top performers.

![Wager Trading Floor](docs/trading-floor.png)

---

## Empirical Benchmark Results (79 Real Django Bug-Fix Commits)

We tested Wager across three controlled 4-way ablations on historical commits from `django/django`, comparing:
* **`single_generalist`** — 1 LLM receiving all 3 context lenses at once
* **`unweighted`** — 5 isolated-lens bettors, equal linear average
* **`unweighted_log_odds`** — 5 isolated-lens bettors, equal log-odds pooling (isolates bankroll + evolution lift)
* **`wager`** — 5 isolated-lens bettors + zero-sum bankrolls + evolutionary bankruptcy + JSD `DIAGNOSE`

### 1. Mixed-Model Module Triage (`django/`, 29 commits · OpenRouter)
| Strategy | Accuracy | Mean Brier ↓ | ECE ↓ | `DIAGNOSE` Saves | Cost / Market |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `single_generalist` | 86.2% | `0.214` | `0.080` | 0 | $0.007 |
| `unweighted` | 89.7% | `0.143` | `0.176` | 0 | $0.017 |
| `unweighted_log_odds` | 89.7% | `0.119` | `0.169` | 1 | $0.017 |
| **`wager`** | **89.7%** | **`0.126`** | **`0.142`** | **1** | **$0.017** |

### 2. Mixed-Model ORM File Localization (`django/db/models`, 25 commits · OpenRouter)
| Strategy | Accuracy | Mean Brier ↓ | ECE ↓ | Bankruptcies | Cost / Market |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `unweighted` | 100% | `0.116` | `0.255` | — | $0.018 |
| `unweighted_log_odds` | 100% | `0.060` | `0.186` | — | $0.018 |
| **`wager`** | **100%** | **`0.017`** *(-71.7% vs log-odds)* | **`0.096`** | **3 liquidated & mutated** | **$0.021** |
| `single_generalist` *(strongest model in hindsight)* | 100% | `0.003` | `0.049` | — | $0.008 |

### 3. Homogeneous Local 9B Model (`django/db/models`, 25 commits · `qwen/qwen3.5-9b` on RTX 3070, $0.00)
| Strategy | Accuracy | 2nd-Half Acc | Mean Brier ↓ | ECE ↓ | `DIAGNOSE` Saves | Cost |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `single_generalist` *(1 Qwen 9B, all 3 lenses)* | 68.0% | 53.8% | `0.458` | `0.195` | 0 | $0.00 |
| `unweighted` | 76.0% | 76.9% | `0.419` | `0.212` | 0 | $0.00 |
| `unweighted_log_odds` | **80.0%** | **76.9%** | **`0.421`** | `0.233` | 2 | $0.00 |
| **`wager`** | 76.0% | 69.2% | `0.440` | **`0.205`** | **3** *(50% of misses)* | **$0.00** |

### Honest Takeaways
1. **Isolated context lenses significantly amplify smaller models:** Splitting a single local `qwen3.5-9b` into 5 focused lenses raised file-localization accuracy from **68% → 76–80%** (+8–12 pts, $0) by preventing context overload.
2. **Zero-sum bankrolls + evolution shine as an unsupervised model router:** On mixed-quality rosters (Run 2), Wager automatically discovered the strongest model, bankrupted 3 weaker models (`gpt-4.1-mini`, `claude-haiku-4.5`, `deepseek-chat-v3`), spawned mutated winners, and cut Brier error by **71.7%** vs. `unweighted_log_odds`.
3. **Disagreement detection (`DIAGNOSE`) catches mistakes before editing:** Flagged **50% of all misses** in Run 3 (3/6) while achieving the best ensemble ECE across Runs 1–3.
4. **Boundary condition (homogeneous rosters over short horizons):** When all 5 bettors use the *exact same* model over 25 commits (Run 3), raw linear bankroll weights slightly overfit to small-sample variance compared to `unweighted_log_odds` (`76%` vs `80%`). Tempered weights (`sqrt(bankroll)`) and bandit pruning of weak bettors are the natural v2 improvements.

---

## Quickstart

Requires **Python 3.12+** and [`uv`](https://docs.astral.sh/uv/).

```powershell
uv sync --locked
uv run wager init
```

* Set `OPENROUTER_API_KEY` for cloud bettors (one key unlocks Gemini, Claude, OpenAI, DeepSeek via LiteLLM), **or** point bettors at any local OpenAI-compatible server (**LM Studio**, `llama-server`, Ollama) for **$0**.
* Edit your bettor roster anytime in `~/.wager/config.toml` (`WAGER_CONFIG_PATH` and `WAGER_DB_PATH` override default paths).

### Using LM Studio / Local OpenAI-Compatible Servers ($0)
In `~/.wager/config.toml`, set `model = "openai/<loaded-model-id>"` and `api_base`:

```toml
[[bettors]]
id = "structuralist-g1"
name = "structuralist"
model = "openai/qwen/qwen3.5-9b"
api_base = "http://127.0.0.1:1234/v1"   # or LAN IP if running on a separate GPU PC
lenses = ["repo_map"]
system_prompt = "Trace imports, types and module boundaries."
temperature = 0.2
```

Local `api_base` endpoints automatically serialize per-endpoint (preventing HTTP 400 busy errors on single-GPU servers), strip `<think>...</think>` blocks, and trip a 120s circuit-breaker to `fallback_model` if offline. Set `WAGER_TIMEOUT_SECONDS` (default `30`) for slower local models.

---

## Connect to Your Coding Agent (MCP)

**Codex (PowerShell, from repo root):**
```powershell
codex mcp add wager -- (Get-Command uv).Source --directory (Get-Location).Path run wager serve
```

**Generic MCP JSON (Claude Code, Cursor, Antigravity, etc.):**
```json
{
  "mcpServers": {
    "wager": {
      "command": "uv",
      "args": ["--directory", "/abs/path/to/wager", "run", "wager", "serve"],
      "env": {
        "OPENROUTER_API_KEY": "sk-or-..."
      }
    }
  }
}
```

Install `skills/wager/SKILL.md` into your agent's skills directory so it knows when to open and settle markets.

### Exposed MCP Tools & Resources
* `wager_open` — Collect blind lens-isolated forecasts; returns consensus odds, JSD, `recommended_action` (`PROCEED` / `DIAGNOSE` / `ASK_HUMAN_OR_EXPLORE` / `PROCEED_CAUTIOUSLY`), and opposing falsifiable claims.
* `wager_resolve` — Settle against an observed outcome (or `auto_detect=True` with `git_diff_path` / `command_exit` oracles), update bankrolls, and run evolutionary bankruptcy checks.
* `wager_void` — Close an abandoned market without payouts (markets older than TTL auto-void on startup).
* `wager_roster` / `wager://roster` — Inspect live leaderboard, domain bankrolls, calibration bins, and evolution lineage.

---

## Trading Floor UI, Warmup & Benchmarks

```powershell
# Launch the live Trading Floor dashboard at http://127.0.0.1:4242
uv run wager ui

# Pre-calibrate live bankrolls against a repo's historical bug fixes
uv run wager warmup --repo /path/to/repo --module-root src --commits 20

# Run a cached 4-way ablation (writes report.json; does not modify live bankrolls)
uv run wager bench --repo /path/to/repo --module-root src --granularity file --commits 25 --out .\results
```

## Tests

```powershell
uv run pytest
```

All 27 unit and integration tests run 100% offline using mocked LLM providers and temporary Git repositories (no API keys required).
