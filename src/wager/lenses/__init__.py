import asyncio
from pathlib import Path
from . import git_history,repo_map,error_diff,minimalist

COLLECTORS = {m.__name__.split(".")[-1]:m.collect for m in (git_history,repo_map,error_diff,minimalist)}


async def gather(root, question, options, focus_files, error_context):
    args = (Path(root).resolve(),question,options,focus_files,error_context)
    return dict(zip(COLLECTORS,await asyncio.gather(*(asyncio.to_thread(fn,*args) for fn in COLLECTORS.values()))))
