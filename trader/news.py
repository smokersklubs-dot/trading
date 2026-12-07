"""News Intelligence: risk filter from the V17 official-feed journal (metadata only).

News never triggers a buy. A record whose topics are configured as blocking refuses new
entries for `news_block_hours` after the moment it was FIRST OBSERVED (not its claimed
publication time), so replays cannot use news before it was actually seen.
"""
import json,sqlite3
from pathlib import Path
NS=1_000_000_000

def load_journal(path):
    """Read-only copy of V17 journal records: [(first_seen_s, topics, title, source)]."""
    if not path:return None
    p=Path(path)
    if p.is_symlink() or not p.is_file():raise ValueError("News journal not found")
    db=sqlite3.connect(f"file:{p.resolve().as_posix()}?mode=ro",uri=True)
    try:rows=db.execute("SELECT body,seen FROM versions ORDER BY seen").fetchall()
    finally:db.close()
    out=[]
    for body,seen in rows[-50000:]:
        b=json.loads(body)
        out.append((int(seen)//NS,tuple(b.get("topics") or ()),str(b.get("title",""))[:200],str(b.get("source",""))))
    return out

def block(records,topics,hours,now_s):
    """Return the blocking topic active at `now_s`, or None. None also when no journal."""
    if not records or not hours:return None
    lo=now_s-hours*3600
    for seen,tps,_,_ in reversed(records):
        if seen>now_s:continue
        if seen<lo:break
        hit=next((t for t in tps if t in topics),None)
        if hit:return hit
    return None

def summary(records,topics,hours,now_s):
    if records is None:return {"status":"non_disponible","records":None,"blocking":None}
    return {"status":"ok","records":len(records),"blocking":block(records,topics,hours,now_s)}
