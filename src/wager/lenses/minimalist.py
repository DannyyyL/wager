from .base import clip


def collect(root,question,options,*_):
    return clip(f"{question}\n{options}\n"+", ".join(sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))))
