"""python -m reporting --snapshots FILE.jsonl --kind daily --day 2026-12-07 --output DIR (outside repo)."""
import argparse,json,os
from pathlib import Path
from .report import build,markdown,KINDS

def private(path):
    p=Path(path).expanduser()
    if p.is_symlink(): raise ValueError("Symlink refused")
    p=p.resolve();repo=Path(__file__).resolve().parents[1]
    if p==repo or repo in p.parents: raise ValueError("Reports with private results must be written outside the repository")
    return p

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--snapshots",required=True);a.add_argument("--kind",choices=tuple(KINDS),required=True)
    a.add_argument("--day",required=True);a.add_argument("--output",required=True)
    x=a.parse_args()
    src=private(x.snapshots)
    if src.stat().st_size>64*1024*1024: raise ValueError("Snapshot budget")
    snaps=[json.loads(l) for l in src.read_text(encoding="utf-8").splitlines() if l.strip()]
    r=build(snaps,x.kind,x.day)
    out=private(x.output);out.mkdir(mode=0o700,exist_ok=True)
    for name,body in ((f"{x.kind}-{x.day}.json",json.dumps(r,indent=2,allow_nan=False)),(f"{x.kind}-{x.day}.md",markdown(r))):
        fd=os.open(out/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as f: f.write(body)
    print(r["data_status"])
if __name__=="__main__":main()
