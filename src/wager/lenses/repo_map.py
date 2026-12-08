import ast
import os
import re
from pathlib import Path
from .base import clip


def collect(root,question,options,focus_files,error_context):
    tree = []
    for base,dirs,files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in {"node_modules","__pycache__","vendor"})
        relative = Path(base).relative_to(root)
        tree.extend(str(relative / name) for name in dirs + sorted(files) if not name.startswith("."))
        if len(relative.parts)>=2:
            dirs.clear()
        if len(tree)>500:
            break
    outlines = []
    seen = set()
    def outline(path, neighbors):
        path = path.resolve()
        if path in seen or not path.is_relative_to(root) or not path.is_file() or path.stat().st_size>500000:
            return
        seen.add(path)
        source = path.read_text(encoding="utf8",errors="replace")
        if path.suffix == ".py":
            try:
                nodes = list(ast.walk(ast.parse(source)))
            except SyntaxError:
                return
            for n in nodes:
                if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef,ast.Import,ast.ImportFrom)):
                    outlines.append(f"{path.name}: {source.splitlines()[n.lineno-1].strip()}")
                if neighbors and isinstance(n,(ast.Import,ast.ImportFrom)):
                    modules = [n.module] if isinstance(n,ast.ImportFrom) and n.module else [a.name for a in n.names]
                    for mod in modules:
                        rel = mod.replace(".","/")
                        for folder in (path.parent,root,root/"src"):
                            outline(folder/(rel+".py"),False)
        elif path.suffix in {".js",".jsx",".ts",".tsx"}:
            outlines.extend(re.findall(r"(?m)^.*(?:import |function |class |interface |=>).*$",source))
            if neighbors:
                for mod in re.findall(r"""from\s+['"](\.[^'"]+)""",source):
                    for ext in ("",".ts",".tsx",".js",".jsx"):
                        outline(path.parent/(mod+ext),False)
    for name in focus_files:
        outline(root/name,True)
    return clip("\n".join(outlines+tree))
