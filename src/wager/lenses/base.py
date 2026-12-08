import subprocess
from typing import Protocol


class LensCollector(Protocol):
    def __call__(self, root, question, options, focus_files, error_context) -> str: ...


def clip(value):
    return value[:6000]


def git(root,*args):
    try:
        r = subprocess.run(["git","-C",str(root),*args],capture_output=True,timeout=2,encoding="utf8",errors="replace")
    except subprocess.TimeoutExpired:
        return ""
    return r.stdout if not r.returncode else ""
