"""Operator-run worker. One bounded research job at a time."""
import argparse,time,logging
from .os_queue import migrate,claim,finish,execute

def main():
    from terminal_api import connect,selected
    parser=argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    migrate(connect)
    while True:
        job=claim(connect)
        if job:
            job_id,lease,payload=job
            try:
                bars,meta=selected(payload["dataset"])
                result=execute(bars,meta,payload)
            except Exception:
                logging.exception("Research job failed: %s",job_id)
                finish(connect,job_id,lease,error="Research job failed; inspect private worker logs")
            else:
                if not finish(connect,job_id,lease,result=result):
                    logging.warning("Result rejected: lease expired for %s",job_id)
        if args.once:return
        if not job:time.sleep(2)
if __name__=="__main__":main()
