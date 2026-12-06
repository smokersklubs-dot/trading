"""Independent local readiness probe. No market or AI connection."""
import os,time,logging
from urllib.request import urlopen
import psycopg

def connect():
    return psycopg.connect(os.environ["DATABASE_URL"],connect_timeout=5,options="-c statement_timeout=5000 -c lock_timeout=3000")
def probe():
    try:
        with urlopen("http://terminal:8000/health",timeout=4) as r:
            return "healthy" if r.status==200 else "unavailable"
    except Exception:return "unavailable"
def heartbeat(connect,table,state):
    if table not in ("worker_status","monitor_status"):raise ValueError("Unknown heartbeat")
    with connect() as db:
        db.execute("INSERT INTO "+table+"(id,state) VALUES (1,%s) ON CONFLICT(id) DO UPDATE SET state=excluded.state,updated_at=now()",(state,))
def main():
    logging.basicConfig(level=logging.INFO)
    previous=None
    while True:
        state=probe()
        try:
            heartbeat(connect,"monitor_status",state)
        except Exception:
            logging.warning("Monitor cannot write heartbeat")
        if state!=previous:
            logging.info("Terminal readiness: %s",state);previous=state
        time.sleep(10)
if __name__=="__main__":main()
