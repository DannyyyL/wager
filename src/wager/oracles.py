import fnmatch
import subprocess
from pathlib import Path


def revision(root,ref):
    return subprocess.check_output(["git","-C",str(root),"rev-parse","--verify","--end-of-options",ref+"^{commit}"],text=True,timeout=3).strip()


def detect(market,options,oracle):
    root = Path(market["workspace_path"])
    if oracle["type"]=="git_diff_path":
        raw = subprocess.check_output(["git","-C",str(root),"diff","--name-only","-z",oracle["base_commit"],"--"],timeout=5)
        paths = raw.decode(errors="replace").split("\0")
        winners = [o["id"] for o in options if o.get("path_glob") and any(fnmatch.fnmatchcase(p,o["path_glob"]) for p in paths)]
        if len(winners)!=1:
            raise ValueError("Diff must identify exactly one option")
        return winners[0], "Changed paths: "+", ".join(filter(None,paths))
    if oracle["type"]=="command_exit":
        argv = oracle["command"]
        if not isinstance(argv,list) or not argv or not all(isinstance(s,str) for s in argv):
            raise ValueError("command must be an argument list")
        result = subprocess.run(argv,cwd=root,timeout=30,capture_output=True)
        return oracle["success_option" if result.returncode==0 else "failure_option"],f"Exit code {result.returncode}"
    raise ValueError("No automatic outcome for this oracle")
