from .base import clip,git


def collect(root,question,options,focus_files,error_context):
    return clip(error_context+"\n"+git(root,"status","--short")+git(root,"diff","--no-ext-diff","--no-textconv"))
