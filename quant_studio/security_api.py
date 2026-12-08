"""Authenticated operational status; no secret values or third-party calls."""
from fastapi import APIRouter,Depends
def install_security(app,auth,connect):
    r=APIRouter(prefix="/api/security",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():
        with connect() as db:
            role=db.execute("SELECT current_user").fetchone()[0]
            def heartbeat(table,threshold):
                row=db.execute("SELECT state,extract(epoch from now()-updated_at) FROM "+table+" WHERE id=1").fetchone()
                if not row:return {"state":"not_started","age_seconds":None}
                age=max(0,float(row[1]))
                return {"state":row[0] if age<=threshold else "stale","age_seconds":round(age,1)}
            queued=db.execute("SELECT count(*) FROM experiment_jobs WHERE status='queued'").fetchone()[0]
            expired=db.execute("SELECT count(*) FROM experiment_jobs WHERE status='running' AND lease_until<now()").fetchone()[0]
            return {"database":"reachable","database_role":role,"monitor":heartbeat("monitor_status",35),
                    "worker":heartbeat("worker_status",150),"queued":queued,"expired_jobs":expired,
                    "market_feed":"blocked","paper_mode":"synthetic_event_replay","agent_runtime":"not_verified","live_orders":False,
                    "api_limits":{"requests_per_peer_per_minute":180,"requests_total_per_minute":360,"concurrent":8,"auth_failures_per_minute":8}}
    app.include_router(r)
