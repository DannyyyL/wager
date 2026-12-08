import os
import urllib.request
from typing import Literal
import typer
from rich import print_json
from .config import configured_bettors, write_config
from .server import initialize,mcp,wager_roster

app = typer.Typer(no_args_is_help=True)


@app.command()
def init():
    """Create configuration, initialize SQLite and check provider availability."""
    typer.echo(str(write_config()))
    initialize()
    typer.echo("OpenRouter key "+("configured" if os.getenv("OPENROUTER_API_KEY") else "missing"))
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags",timeout=1):
            typer.echo("Ollama reachable")
    except OSError:
        typer.echo("Ollama unavailable")
    bases = {b.api_base.rstrip("/") for b in configured_bettors() if b.api_base}
    for base in sorted(bases):
        try:
            request = urllib.request.Request(base + "/models")
            key = os.getenv("WAGER_LOCAL_API_KEY", "lm-studio")
            request.add_unredirected_header("Authorization", f"Bearer {key}")
            with urllib.request.urlopen(request, timeout=2):
                typer.echo(f"{base} reachable")
        except (OSError, ValueError) as exc:
            typer.echo(f"{base} unavailable ({exc})")


@app.command()
def roster():
    """Show current rankings and lineage."""
    initialize()
    print_json(data=wager_roster())


@app.command()
def serve(http:bool=False):
    """Start the Wager MCP server over stdio or streamable HTTP."""
    initialize()
    mcp.run(transport="streamable-http" if http else "stdio")

@app.command()
def warmup(repo: str=typer.Option(...), commits:int=30, module_root:str="",
           granularity:Literal["module","file"]="module"):
    """Calibrate local bankrolls against historical fixes."""
    import asyncio
    from .warmup import replay
    rows = asyncio.run(replay(repo,commits,module_root=module_root,granularity=granularity))
    typer.echo(f"Settled {len(rows)} historical markets.")


@app.command()
def bench(repo:str=typer.Option(...),commits:int=50,out:str="results",frontier_turn_usd:float|None=None, module_root:str="",
           granularity:Literal["module","file"]="module"):
    """Compare four forecast strategies on the same cached observations."""
    import asyncio
    from .bench import benchmark
    print_json(data=asyncio.run(benchmark(repo,commits,out,frontier_turn_usd,module_root=module_root,granularity=granularity)))

@app.command()
def ui(port:int=4242):
    """Serve the live local Trading Floor."""
    import uvicorn
    initialize()
    uvicorn.run("wager.ui.app:app",host="127.0.0.1",port=port)
