import json
import os
import tomllib
from pathlib import Path
from .models import Bettor
from .db import now

SLOTS = [
    ("historian","openrouter/google/gemini-3.8-flash",["git_history"],"Use base rates, regressions and churn."),
    ("structuralist","openrouter/anthropic/claude-haiku-4.5",["repo_map"],"Trace imports, types and module boundaries."),
    ("skeptic","openrouter/openai/gpt-4.1-mini",["error_diff"],"Challenge the obvious diagnosis using failure evidence."),
    ("minimalist","ollama/qwen2.5-coder:7b",["minimalist"],"Prefer the narrowest sufficient explanation."),
    ("generalist","openrouter/google/gemini-3.8-flash",["git_history","repo_map","error_diff"],"Synthesize all available evidence.")]


def config_path():
    return Path(os.getenv("WAGER_CONFIG_PATH",Path.home()/".wager/config.toml"))


def defaults():
    return [Bettor(id=name+"-g1",name=name,model=model,lenses=lenses,system_prompt=prompt,
        fallback_model="openrouter/deepseek/deepseek-chat-v3-0324" if name=="minimalist" else None)
        for name,model,lenses,prompt in SLOTS]


def write_config():
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("x",encoding="utf8") as f:
            for b in defaults():
                print("[[bettors]]",file=f)
                for k,v in b.model_dump(exclude_none=True).items():
                    print(f"{k} = {json.dumps(v)}",file=f)
    return path


def configured_bettors():
    path = config_path()
    return [Bettor(**b) for b in tomllib.loads(path.read_text(encoding="utf8"))["bettors"]] if path.exists() else defaults()


def seed(db):
    for b in configured_bettors():
        db.execute("""INSERT INTO bettors(id,name,model,lenses_json,system_prompt,temperature,fallback_model,api_base,created_at)
            VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET model=excluded.model,lenses_json=excluded.lenses_json,
            system_prompt=excluded.system_prompt,temperature=excluded.temperature,fallback_model=excluded.fallback_model,api_base=excluded.api_base""",
            (b.id,b.name,b.model,json.dumps(b.lenses),b.system_prompt,b.temperature,b.fallback_model,b.api_base,now()))
