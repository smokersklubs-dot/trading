"""Measure real elapsed service availability. Does not certify market trading."""
import argparse,hashlib,json,math,os,re,shutil,time
from pathlib import Path
from scripts.local_f09 import ROOT,read_secrets
from scripts.soak_v16 import client
from market_v18.alpha import digest
from market_v20.__main__ import private

def check(paper,security,release,prev=None):
    if paper.get("heartbeat")!="fresh" or not isinstance(paper.get("snapshot"),dict):raise ValueError("V20 heartbeat")
    snap=paper["snapshot"];r=snap["report"]
    if snap.get("status") not in ("running","completed") or r.get("fault") or r.get("halted"):raise ValueError("V20 runtime fault or halt")
    for x in (paper,snap,r):
        if x.get("live_orders") is not False or x.get("promotion_allowed") is not False or type(x.get("real_capital_eur")) is not int or x["real_capital_eur"]!=0:raise ValueError("Unsafe mode")
    if paper.get("market_feed_connected") is not False or snap.get("market_feed_connected") is not False or r.get("live_connected") is not False or r.get("source")!="synthetic_fixture":raise ValueError("Non-synthetic source")
    if security.get("database_role")!="sklubs_app" or security.get("monitor",{}).get("state")!="healthy" or security.get("worker",{}).get("state") not in ("idle","busy") or security.get("expired_jobs")!=0:raise ValueError("Service/DB status")
    if release.get("release_approved") is not False or release.get("hft_runtime")!="excluded" or release.get("live_orders") is not False:raise ValueError("Release fence")
    age=paper["age_seconds"];elapsed=snap["process_elapsed_s"]
    if any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in (age,elapsed)) or age>12:raise ValueError("Heartbeat age")
    for k in ("observations","orders"):
        if type(r[k]) is not int or r[k]<0:raise ValueError("Cursor")
    if r["observations"]>300 or (snap["status"]=="completed" and r["observations"]!=300):raise ValueError("Completion")
    if not re.fullmatch("[a-f0-9]{32}",snap["instance_id"]):raise ValueError("Process instance")
    x={"instance_id":snap["instance_id"],"session":r["session"],"published_ns":int(snap["published_ns"]),"process_elapsed_s":elapsed,
       "observations":r["observations"],"orders":r["orders"],"status":snap["status"],"report_age_s":age,"report_sha256":digest(r),"journal_head":r["journal_head"]}
    if prev:
        if any(x[k]!=prev[k] for k in ("instance_id","session")):raise ValueError("Process restart/session changed")
        if any(x[k]<prev[k] for k in ("process_elapsed_s","published_ns","observations","orders")):raise ValueError("Checkpoint regressed")
        if x["observations"]==prev["observations"] and x["report_sha256"]!=prev["report_sha256"]:raise ValueError("Wallet changed without observation")
        if prev["status"]=="completed" and (x["status"]!="completed" or x["report_sha256"]!=prev["report_sha256"]):raise ValueError("Completed wallet changed")
        if x["published_ns"]==prev["published_ns"]:raise ValueError("Heartbeat did not advance")
    return x
def run(get,output,duration,interval):
    if type(duration) is not int or type(interval) is not int or not 1<=interval<=60 or not interval<=duration<=604800:raise ValueError("Soak bounds")
    output=private(output)
    if not output.parent.is_dir():raise ValueError("Existing private output directory")
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    start=time.monotonic();prev=None;last=None;samples=0;worst=0;counts={};h=hashlib.sha256();last_progress=start
    with os.fdopen(fd,"wb") as f:
        def emit(x):
            raw=json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()+b"\n"
            f.write(raw);f.flush();os.fsync(f.fileno());return raw
        emit({"kind":"start","target_seconds":duration,"interval_seconds":interval,"wall_ns":str(time.time_ns()),"scope":"synthetic_service_availability"})
        try:
            while True:
                tick=time.monotonic()
                x=check(get("/api/paper-v20/status"),get("/api/security/status"),get("/api/release-v16/status"),prev)
                if last is not None and tick-last>max(interval*2,interval+15):raise ValueError("Sampling gap")
                if prev is None or x["observations"]>prev["observations"]:last_progress=tick
                if x["status"]=="running" and tick-last_progress>60:raise ValueError("Replay stalled")
                elapsed=time.monotonic()-start
                x.update(kind="sample",elapsed_seconds=round(elapsed,3),wall_ns=str(time.time_ns()),host_free_gib=round(shutil.disk_usage(output.parent).free/1024**3,3))
                h.update(emit(x));samples+=1;worst=max(worst,x["report_age_s"]);counts[x["status"]]=counts.get(x["status"],0)+1;prev=x;last=tick
                if elapsed>=duration:break
                # Avoid tiny terminal samples that cannot observe a new 2s heartbeat.
                time.sleep(interval)
            result={"kind":"end","result":"passed","elapsed_seconds":round(time.monotonic()-start,3),"samples":samples,"states":counts,"max_report_age_s":worst,"samples_sha256":h.hexdigest(),"live_orders":False,"financial_validation":False,"note":"Real elapsed service observation including idle periods, NOT continuous market or strategy validation."}
            emit(result);return result
        except BaseException as e:
            emit({"kind":"end","result":"failed_or_interrupted","elapsed_seconds":round(time.monotonic()-start,3),"samples":samples,"error_type":type(e).__name__})
            raise
def main():
    p=argparse.ArgumentParser(description="V20 target wall-clock soak")
    p.add_argument("--duration",choices=("24h","7d"),required=True);p.add_argument("--interval",type=int,default=30)
    p.add_argument("--output",required=True);p.add_argument("--confirm-synthetic",action="store_true")
    p.add_argument("--password-file")
    a=p.parse_args()
    if not a.confirm_synthetic or not 15<=a.interval<=60:p.error("Confirm synthetic service and 15–60s samples")
    if a.password_file:
        path=private(a.password_file)
        if not path.is_file() or path.stat().st_mode&0o077 or path.stat().st_size>256:p.error("Private password file")
        pw=path.read_text().strip()
        if not re.fullmatch(r"[A-Za-z0-9._~-]{24,128}",pw):p.error("Password format")
    else:pw=read_secrets(ROOT)["TERMINAL_PASSWORD"]
    print(json.dumps(run(client(pw),a.output,86400 if a.duration=="24h" else 604800,a.interval),indent=2))
if __name__=="__main__":main()
