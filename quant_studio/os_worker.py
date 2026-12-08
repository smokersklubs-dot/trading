"""Operator-run worker with a hard child-process deadline."""
import argparse,time,logging,json,subprocess,sys,os
from dataclasses import asdict
from .advanced import Bar
from .os_queue import migrate,claim,finish,execute

def execute_bounded(bars,meta,payload,timeout=120):
    raw=json.dumps({"bars":[asdict(x) for x in bars[-5000:]],"meta":meta,"payload":payload},allow_nan=False)
    proc=subprocess.run([sys.executable,"-m","quant_studio.os_worker","--child"],
                        input=raw,text=True,capture_output=True,timeout=timeout,check=True,
                        env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL','SYSTEMROOT','WINDIR','TEMP','TMP')})
    return json.loads(proc.stdout)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true")
    parser.add_argument("--child",action="store_true",help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.child:
        data=json.load(sys.stdin)
        r=execute([Bar(**x) for x in data["bars"]],data["meta"],data["payload"])
        print(json.dumps(r,allow_nan=False))
        return
    from terminal_api import connect,selected
    logging.basicConfig(level=logging.INFO)
    migrate(connect)
    from .service_monitor import heartbeat
    while True:
        if os.getenv('SKLUBS_SCHEMA_MANAGED')=='1':heartbeat(connect,'worker_status','idle')
        job=claim(connect)
        if job:
            job_id,lease,payload=job
            try:
                if os.getenv('SKLUBS_SCHEMA_MANAGED')=='1':heartbeat(connect,'worker_status','busy')
                bars,meta=selected(payload["dataset"])
                result=execute_bounded(bars,meta,payload)
            except subprocess.TimeoutExpired:
                logging.warning("Research job exceeded 120 s: %s",job_id)
                finish(connect,job_id,lease,error="Research job timed out")
            except Exception:
                logging.exception("Research job failed: %s",job_id)
                finish(connect,job_id,lease,error="Research job failed; inspect private worker logs")
            else:
                if not finish(connect,job_id,lease,result=result):
                    logging.warning("Result rejected: lease expired for %s",job_id)
        if args.once:
            if os.getenv('SKLUBS_SCHEMA_MANAGED')=='1':heartbeat(connect,'worker_status','stopped')
            return
        if not job:time.sleep(2)
if __name__=="__main__":main()
