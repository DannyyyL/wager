from collections import Counter
from .base import git, clip


def collect(root,*_):
    churn = git(root,"log","--since=30 days ago","--format=","--name-only").splitlines()
    fixes = git(root,"log","-i","-E","--grep=fix|bug|revert|hotfix","-8","--oneline")
    return clip(str(Counter(filter(None,churn)).most_common(15))+"\n"+fixes+git(root,"log","-25","--oneline","--stat"))
