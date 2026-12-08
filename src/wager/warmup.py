import hashlib
import json
import re
import subprocess
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import NamedTemporaryFile
from . import bettors
from .server import initialize,active,record,settle
from .lenses.base import clip



def git(repo,*args):
    return subprocess.check_output(["git","-C",str(repo),*args],encoding="utf8",errors="replace").strip()


ANCILLARY_DIRS = {"tests", "test", "docs", "doc", ".github", "scripts", "examples", "benchmarks"}
SOURCE_SUFFIXES = {".py", ".ts", ".js", ".go", ".rs"}


def module_prefix(module_root):
    root = PurePosixPath(str(module_root).replace(chr(92), "/"))
    if root.is_absolute() or PureWindowsPath(module_root).drive or ".." in root.parts:
        raise ValueError("module_root must be a directory relative to the repository")
    return root.as_posix() + "/" if root.parts else ""


def code_modules(paths, prefix, granularity="module"):
    """Yield the in-scope target for each eligible source file."""
    for path in paths:
        if not path.startswith(prefix):
            continue
        relative = PurePosixPath(path[len(prefix):])
        if relative.suffix.lower() not in SOURCE_SUFFIXES or relative.name == "__init__.py":
            continue
        if any(part.startswith(".") or part.lower() in ANCILLARY_DIRS for part in relative.parts):
            continue
        yield relative.as_posix() if granularity == "file" else relative.parts[0]


def cases(repo,limit,module_root="", granularity="module"):
    prefix = module_prefix(module_root)
    if granularity not in {"module", "file"}:
        raise ValueError("granularity must be module or file")
    file_mode = granularity == "file"
    if limit < 1:
        raise ValueError("commits must be positive")
    found = []
    for line in git(repo,"log","--no-merges","-i","-E","--grep=fix|bug|issue|hotfix|revert","--format=%H%x09%P%x09%s").splitlines():
        commit,parent,subject = line.split("\t",2)
        if not parent:
            continue
        changed = git(repo,"show","--format=","--no-renames","--name-only","-z",commit).split("\0")
        touched = list(code_modules(changed, prefix, granularity))
        if not 1 <= len(touched) <= (1 if file_mode else 5) or len(set(touched)) != 1:
            continue
        winner = touched[0]
        scoped_paths = [prefix.rstrip("/")] if prefix else []
        paths = git(repo,"--literal-pathspecs","ls-tree","-r","--name-only","-z",parent,"--",*scoped_paths)
        candidates = set(code_modules(paths.split("\0"), prefix, granularity))
        if winner not in candidates or len(candidates) < (5 if file_mode else 3):
            continue
        # Sample plausible alternatives reproducibly, then order independently of the outcome.
        ranked = sorted(candidates,key=lambda d:hashlib.sha256((parent+d).encode()).digest())
        choices = sorted([winner]+[d for d in ranked if d!=winner][:4])
        subject = re.sub(r"(?:[\w.-]+[/\\])+[\w.-]+","the affected component",subject)
        names = ({PurePosixPath(p).name for p in choices} if file_mode else candidates) | {PurePosixPath(p).name for p in changed if p}
        names.update(PurePosixPath(name).stem for name in tuple(names))
        for word in sorted(names,key=len,reverse=True):
            subject = re.sub(r"(?<!\w)"+re.escape(word)+r"(?!\w)","component",subject,flags=re.I)
        found.append((parent,commit,f"Which {granularity} explains this issue? "+subject,choices,winner))
        if len(found)==limit:
            break
    return reversed(found)


def historical_context(repo,parent,question,options,module_root="", granularity="module"):
    paths = git(repo,"ls-tree","-r","--name-only",parent).splitlines()
    tree = sorted({"/".join(p.split("/")[:3]) for p in paths})
    dirs = git(repo,"ls-tree","-d","--name-only",parent)
    history = git(repo,"log","-25","--oneline","--stat",parent)
    prefix = module_prefix(module_root)
    modules = [prefix + option["id"] for option in options]
    if granularity == "file":
        tree = ["Candidate files:", *modules, "", *tree]
    recent_changes = git(repo, "--literal-pathspecs", "log", "-3", "--format=%h %s%n%b",
                         "--stat", parent, "--", *modules)
    return dict(repo_map=clip("\n".join(tree)),git_history=clip(history),error_diff=clip(recent_changes),
        minimalist=clip(f"{question}\n{options}\n{dirs}"))


async def replay(repo,limit,path=None,cache_dir=None,benchmark=False,module_root="", granularity="module"):
    initialize(path)
    baseline = active(path)
    results = []
    for parent,commit,q,choices,winner in cases(repo,limit,module_root,granularity):
        options = [dict(id=d,label=d) for d in choices]
        contexts = historical_context(repo,parent,q,options,module_root,granularity)
        current = active(path)
        lineup = {b["id"]:b for b in (baseline+current if benchmark else current)}
        predictions = []
        pending = []
        files = {}
        for b in lineup.values():
            signature = [q,options,contexts]+[b[k] for k in ("model","fallback_model","temperature","lenses_json","system_prompt")]
            if b["api_base"]:
                signature.append(b["api_base"])
            if cache_dir:
                key = hashlib.sha256(json.dumps(signature,sort_keys=True).encode()).hexdigest()
                file = cache_dir/(key+".json")
                files[b["id"]] = file
                if file.exists():
                    predictions.append(dict(json.loads(file.read_text()),bettor_id=b["id"]))
                    continue
            pending.append(b)
        fresh = await bettors.fanout(pending,q,options,contexts)
        for bid in fresh:
            if cache_dir:
                file = files[bid["bettor_id"]]
                with NamedTemporaryFile(mode="w",dir=cache_dir,delete=False,encoding="utf8") as tmp:
                    json.dump(bid,tmp)
                Path(tmp.name).replace(file)
        predictions.extend(fresh)
        if benchmark and not any(b["bettor_id"] == "generalist-g1" for b in predictions):
            # Keep skipped outcomes out of the shadow ledger and future weights.
            results.append((commit, winner, None, predictions))
            continue
        ids = {b["id"] for b in current}
        market = record(path,q,options,"debugging",repo,None,[b for b in predictions if b["bettor_id"] in ids],0)
        settle(path,market["market_id"],winner,"Historical fix "+commit)
        results.append((commit,winner,market,predictions))
    return results
