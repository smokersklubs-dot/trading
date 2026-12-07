"""Verified V8 input -> immutable local decision journal and bounded read-only summary."""
import hashlib,json,os,uuid,tempfile,shutil,fcntl
from pathlib import Path
from collections import Counter
from market_v8.events import canonical,NS
from market_v8.store import verify,sha,fsync_dir,flush_file,safe_root
from .scanner import scan,rank_at,ENGINE,CONFIG
MAX_BYTES=64*1024*1024
MAX_RUNS=64
MAX_ROOT_BYTES=512*1024*1024

def digest(value):return hashlib.sha256(canonical(value)).hexdigest()

def analyze(paths,cutoff=None,authorized=False):
    if not 1<=len(paths)<=2:raise ValueError("Select one or two distinct market captures")
    results=[];inputs=[]
    for p in paths:
        events,manifests=verify(p)
        if events[0]["source"]!="synthetic_fixture" and (not authorized or not os.getenv("SKLUBS_V9_ANALYSIS_PERMISSION_KRAKEN","").strip()):
            raise ValueError("Real archive research permission required")
        r=scan(events);results.append(r)
        inputs.append({"source":r["source"],"symbol":r["symbol"],"session":r["session"],"manifest_sha256":digest(manifests)})
    if len({r["symbol"] for r in results})!=len(results) or len({r["source"] for r in results})!=1:
        raise ValueError("Use distinct symbols with the same source")
    results.sort(key=lambda r:r["symbol"]);inputs.sort(key=lambda r:r["symbol"])
    if cutoff is None:cutoff=min(int(r["last_ns"]) for r in results)-1
    if type(cutoff) is not int or not 0<=cutoff<2**63:raise ValueError("Invalid as-of time")
    rows=[];markets=[]
    for r in results:
        counts=Counter(x["status"] for x in r["rows"])
        flags=Counter(f for x in r["rows"] for f in x["flags"])
        reasons=Counter(f for x in r["rows"] for f in x["reasons"])
        # Retrospective gate is separate from the causal per-event rows.
        markets.append({k:r[k] for k in ("symbol","session","source","complete","fatal","first_ns","last_ns","event_count")}|
          {"evaluations":len(r["rows"]),"candidates_observed":counts["candidate"],
           "refused":counts["refused"],"flags":dict(flags),"reasons":dict(reasons),
           "archive_eligible_for_research":r["complete"]})
        rows.extend(r["rows"])
    rows.sort(key=lambda x:(int(x["observed_ns"]),x["symbol"],x["seq"]))
    request={"engine":ENGINE,"config":CONFIG,"inputs":inputs,"as_of_ns":str(cutoff)}
    ident=digest(request)
    ranking=rank_at(results,cutoff)
    summary={"schema":1,"id":ident,**request,"source":results[0]["source"],
             "mode":"offline_research","live_connected":False,"live_orders":False,"execution_allowed":False,
             "markets":markets,"observations":len(rows),"candidate_observations":sum(x["status"]=="candidate" for x in rows),
             "refused_observations":sum(x["status"]=="refused" for x in rows),
             "ranking":ranking,"recent":rows[-20:],
             "recent_candidates":[x for x in rows if x["status"]=="candidate"][-20:],
             "recent_refused":[x for x in rows if x["status"]=="refused"][-20:],
             "note":"Historical sampled observations only. Score is heuristic intensity, not profit probability. No execution. Incomplete archives excluded from ranking. No proof of exchange completeness."}
    return ident,summary,rows

def verify_run(path):
    path=Path(path)
    if path.is_symlink() or not path.is_dir():raise ValueError("Unsafe journal path")
    files=[path/"summary.json",path/"decisions.jsonl",path/"manifest.json"]
    if any(p.is_symlink() or not p.is_file() for p in files):raise ValueError("Missing or unsafe journal file")
    s,j,m=files
    if s.stat().st_size>256*1024 or j.stat().st_size>MAX_BYTES or m.stat().st_size>4096:raise ValueError("Journal size budget")
    meta=json.loads(m.read_bytes())
    if meta["id"]!=path.name or sha(s)!=meta["summary_sha256"] or sha(j)!=meta["journal_sha256"]:
        raise ValueError("Journal integrity failure")
    summary=json.loads(s.read_bytes())
    if summary["id"]!=path.name or summary["observations"]!=meta["rows"]:raise ValueError("Journal metadata mismatch")
    with j.open("rb") as f:
        if sum(1 for _ in f)!=meta["rows"]:raise ValueError("Journal row count mismatch")
    return summary

def persist(root,ident,summary,rows):
    root=safe_root(root)
    if digest({k:summary[k] for k in ("engine","config","inputs","as_of_ns")})!=ident or summary["id"]!=ident:
        raise ValueError("Invalid journal identity")
    lockfd=os.open(root/".writer.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    with os.fdopen(lockfd,"w") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        dest=root/ident
        if dest.exists():
            if verify_run(dest)!=summary:raise ValueError("Existing run collision")
            wanted=hashlib.sha256()
            for row in rows:wanted.update(canonical(row)+b"\n")
            if sha(dest/"decisions.jsonl")!=wanted.hexdigest():raise ValueError("Existing journal differs from deterministic replay")
        else:
            if len([p for p in root.iterdir() if p.is_dir()])>=MAX_RUNS:raise ValueError("Journal retention review required")
            size=0
            for p in root.rglob("*"):
                if p.is_symlink():raise ValueError("Journal symlinks forbidden")
                if p.is_file():size+=p.stat().st_size
            if size>MAX_ROOT_BYTES-MAX_BYTES or shutil.disk_usage(root).free<256*1024**2:raise ValueError("Journal disk reserve")
            temp=Path(tempfile.mkdtemp(prefix=".pending-",dir=root))
            try:
                j=temp/"decisions.jsonl";total=0
                with j.open("wb") as f:
                    for row in rows:
                        raw=canonical(row)+b"\n";total+=len(raw)
                        if total>MAX_BYTES:raise ValueError("Journal byte budget")
                        f.write(raw)
                    f.flush();os.fsync(f.fileno())
                s=temp/"summary.json";raw=canonical(summary)
                if len(raw)>256*1024:raise ValueError("Summary byte budget")
                s.write_bytes(raw);flush_file(s)
                m=temp/"manifest.json";m.write_bytes(canonical({"id":ident,"rows":len(rows),"journal_sha256":sha(j),"summary_sha256":sha(s)}))
                flush_file(m);fsync_dir(temp);os.rename(temp,dest);fsync_dir(root)
            finally:
                if temp.exists():shutil.rmtree(temp)
            verify_run(dest)
        # Only bounded summary is shared with the existing read-only terminal mount.
        fd,name=tempfile.mkstemp(prefix=".latest-",dir=root)
        try:
            with os.fdopen(fd,"wb") as f:
                os.fchmod(f.fileno(),0o644);f.write(canonical(summary));f.flush();os.fsync(f.fileno())
            os.replace(name,root/"latest.json");fsync_dir(root)
        finally:
            if os.path.exists(name):os.unlink(name)
    return summary

def run(paths,root,cutoff=None,authorized=False):
    return persist(root,*analyze(paths,cutoff,authorized))
