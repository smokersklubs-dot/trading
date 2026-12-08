"""Stopped-runner snapshot, integrity manifest and disposable restore verification.
No uploads, encryption, or deletion of original state. Local trusted filesystem.
"""
import argparse,os,fcntl,stat,shutil,tempfile,json,sqlite3
from pathlib import Path
from market_v8.store import sha,fsync_dir,flush_file
from market_v8.events import canonical
from market_v9.journal import digest
from .runner import Runner
MAX_BYTES=5*1024**3
MAX_FILES=30000

def inventory(root):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError("Unsafe state directory")
    out=[];total=0
    for p in sorted(root.rglob("*")):
        if p.is_symlink():raise ValueError("Symlink in state")
        if p.is_dir():continue
        rel=p.relative_to(root).as_posix()
        if rel==".runner.lock":continue
        if not stat.S_ISREG(p.stat().st_mode):raise ValueError("Nonregular state file")
        total+=p.stat().st_size
        if total>MAX_BYTES or len(out)>=MAX_FILES:raise ValueError("Backup budget")
        out.append({"path":rel,"bytes":p.stat().st_size,"sha256":sha(p)})
    if not any(x["path"]=="paper.sqlite" for x in out):raise ValueError("Missing checkpoint")
    return out

def snapshot(source,destination):
    source=Path(source);destination=Path(destination)
    if source.is_symlink() or not source.is_dir():raise ValueError("Unsafe source")
    source=source.resolve()
    if destination.exists() or destination.is_symlink():raise ValueError("Destination must not exist")
    target=destination.resolve()
    if target.is_relative_to(source) or source.is_relative_to(target):raise ValueError("Separate backup location required")
    target.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(source/".runner.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        before=inventory(source)
        tmp=Path(tempfile.mkdtemp(prefix=".v16-snapshot-",dir=target.parent))
        try:
            state=tmp/"state";state.mkdir(mode=0o700)
            for x in before:
                src=source/x["path"];dst=state/x["path"];dst.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
                shutil.copyfile(src,dst);dst.chmod(0o600);flush_file(dst)
            if inventory(state)!=before or inventory(source)!=before:raise ValueError("Source changed during backup")
            manifest={"schema":1,"scope":"synthetic_paper_state","files":before,"inventory_sha256":digest(before)}
            mf=tmp/"manifest.json";mf.write_bytes(canonical(manifest));mf.chmod(0o600);flush_file(mf)
            for d in sorted([p for p in state.rglob("*") if p.is_dir()],key=lambda p:-len(p.parts)):fsync_dir(d)
            fsync_dir(state);fsync_dir(tmp);os.rename(tmp,target);fsync_dir(target.parent)
            return manifest
        finally:
            if tmp.exists():shutil.rmtree(tmp)

def fingerprint(root):
    r=Runner(root)
    try:
        # Verify exact wallet, checkpoint, all journal rows, and underlying archive manifest.
        report={k:v for k,v in r.report().items() if k!="published_ns"}
        ledger=[json.loads(x[0]) for x in r.db.execute("SELECT event FROM ledger ORDER BY revision,ordinal")]
        if r.db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("SQLite integrity")
        return {"session":r.sid,"cursor":r.cursor,"revision":r.revision,"status":r.status,
             "report_sha256":digest(report),"ledger_sha256":digest(ledger),"ledger_rows":len(ledger),"manifest_sha256":r.manifest}
    finally:r.close()

def restore(backup,destination):
    backup=Path(backup);destination=Path(destination)
    if backup.is_symlink() or not backup.is_dir() or (backup/"manifest.json").is_symlink():raise ValueError("Unsafe backup")
    if destination.exists() or destination.is_symlink():raise ValueError("Restore requires a NEW directory")
    target=destination.resolve()
    if target.is_relative_to(backup.resolve()) or backup.resolve().is_relative_to(target):raise ValueError("Separate restore directory required")
    raw=(backup/"manifest.json").read_bytes()
    if len(raw)>8*1024**2:raise ValueError("Manifest budget")
    m=json.loads(raw);actual=inventory(backup/"state")
    if m.get("schema")!=1 or m.get("scope")!="synthetic_paper_state" or m.get("files")!=actual or m.get("inventory_sha256")!=digest(actual):raise ValueError("Backup integrity mismatch")
    # Inventory comes from inspected regular files; never extract user-controlled archive paths.
    target.parent.mkdir(parents=True,exist_ok=True);target.mkdir(mode=0o700)
    for x in actual:
        dst=target/x["path"];dst.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        shutil.copyfile(backup/"state"/x["path"],dst);dst.chmod(0o600)
    if inventory(target)!=actual:raise ValueError("Restore copy mismatch")
    return fingerprint(target)

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("snapshot","restore"):
        a=sub.add_parser(name);a.add_argument("source");a.add_argument("destination");a.add_argument("--confirm-stopped",action="store_true")
    a=sub.add_parser("verify");a.add_argument("source");a.add_argument("--confirm-stopped",action="store_true")
    a=p.parse_args()
    if not a.confirm_stopped:p.error("Confirm stopped synthetic state or isolated restore")
    r=snapshot(a.source,a.destination) if a.cmd=="snapshot" else restore(a.source,a.destination) if a.cmd=="restore" else fingerprint(a.source)
    print(json.dumps(r,indent=2))
if __name__=="__main__":main()
