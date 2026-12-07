"""Actual wall-clock private synthetic service acceptance, not market/strategy validation."""
import argparse,base64,json,os,time,hashlib,shutil,re,stat
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler,Request
from scripts.local_f09 import read_secrets,ROOT
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("Unexpected redirect")
def client(password):
    token=base64.b64encode(("research:"+password).encode()).decode()
    opener=build_opener(ProxyHandler({}),NoRedirect())
    def get(path):
        req=Request("http://127.0.0.1:8000"+path,headers={"Authorization":"Basic "+token})
        with opener.open(req,timeout=10) as r:
            raw=r.read(512*1024+1)
            if len(raw)>512*1024:raise ValueError("Response budget")
            return json.loads(raw)
    return get
def check_sample(paper,security,release,previous=None):
    r=paper.get("report")
    if paper.get("heartbeat")!="fresh" or not r or r["status"] not in ("running","completed"):
        raise ValueError("Paper heartbeat or state unhealthy")
    if any(r.get(k) is not False for k in ("live_orders","live_connected","provider_authorized","execution_allowed")):raise ValueError("Unexpected paper scope")
    if security.get("database_role")!="sklubs_app" or security.get("monitor",{}).get("state")!="healthy" or security.get("worker",{}).get("state") not in ("idle","busy") or security.get("expired_jobs")!=0:raise ValueError("Service/DB status unhealthy")
    if release.get("release_approved") is not False or release.get("hft_runtime")!="excluded" or release.get("live_orders") is not False:raise ValueError("Release fence violated")
    sample={k:r[k] for k in ("session","manifest_sha256","cursor","revision","status","global_halt","equity")}
    sample["report_age_seconds"]=paper["age_seconds"]
    if previous:
        if any(sample[k]!=previous[k] for k in ("session","manifest_sha256")) or sample["cursor"]<previous["cursor"] or sample["revision"]<previous["revision"]:
            raise ValueError("Session changed or checkpoint regressed")
        if previous["status"]=="completed" and (sample["status"]!="completed" or sample["equity"]!=previous["equity"]):raise ValueError("Completed wallet changed")
    return sample
def run(get,output,duration,interval):
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    start=time.monotonic();prev=None;counts={};samples=0;worst=0;hashes=hashlib.sha256()
    with os.fdopen(fd,"wb") as f:
        def emit(x):
            raw=json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()+b"\n"
            f.write(raw);f.flush();os.fsync(f.fileno());return raw
        emit({"kind":"start","wall_ns":str(time.time_ns()),"target_seconds":duration,"interval_seconds":interval,"scope":"synthetic_service_uptime_only"})
        try:
            while True:
                tick=time.monotonic()
                sample=check_sample(get("/api/realtime-v15/status"),get("/api/security/status"),get("/api/release-v16/status"),prev)
                elapsed=time.monotonic()-start
                if prev and tick-last_tick>max(interval*2,interval+15):raise ValueError("Sampling gap exceeded budget")
                sample.update(kind="sample",elapsed_seconds=round(elapsed,3),wall_ns=str(time.time_ns()),
                    host_filesystem_free_gib=round(shutil.disk_usage(output.parent).free/1024**3,3))
                hashes.update(emit(sample));prev=sample;last_tick=tick;samples+=1
                counts[sample["status"]]=counts.get(sample["status"],0)+1;worst=max(worst,sample["report_age_seconds"])
                if elapsed>=duration:break
                time.sleep(min(interval,max(0,duration-elapsed)))
            report={"kind":"end","result":"passed","elapsed_seconds":round(time.monotonic()-start,3),
              "samples":samples,"states":counts,"max_report_age_seconds":worst,"samples_sha256":hashes.hexdigest(),
              "live_orders":False,"financial_validation":False,"note":"A completed finite replay tests service uptime, not continuous market ingestion or trade execution."}
            emit(report);return report
        except BaseException as e:
            emit({"kind":"end","result":"failed_or_interrupted","elapsed_seconds":round(time.monotonic()-start,3),"samples":samples,"error_type":type(e).__name__})
            raise
def main():
    p=argparse.ArgumentParser(description="V16 real wall-clock synthetic service soak")
    p.add_argument("--duration",choices=["24h","7d"],required=True)
    p.add_argument("--interval",type=int,default=30);p.add_argument("--output",required=True)
    p.add_argument("--confirm-synthetic",action="store_true")
    p.add_argument("--password-file",help="Owner-only terminal password file, not a command-line secret")
    a=p.parse_args()
    if not a.confirm_synthetic or not 15<=a.interval<=60:p.error("Confirm synthetic service and 15–60s sample interval")
    if a.password_file:
        path=Path(a.password_file)
        if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode)&0o077 or path.stat().st_size>256:raise ValueError("Unsafe password file")
        password=path.read_text().strip()
        if not re.fullmatch(r"[A-Za-z0-9._~-]{24,128}",password):raise ValueError("Invalid password")
    else:password=read_secrets(ROOT)["TERMINAL_PASSWORD"]
    r=run(client(password),a.output,86400 if a.duration=="24h" else 7*86400,a.interval)
    print(json.dumps(r,indent=2))
if __name__=="__main__":main()
