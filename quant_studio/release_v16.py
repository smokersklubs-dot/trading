"""Explicit release-state contract. Evidence statuses are not financial validation."""
from fastapi import APIRouter,Depends
GATES=[
 ("runtime","Native HFT isolated","implemented","Python V13/V15 only; native regression remains separate"),
 ("synthetic","Synthetic functional acceptance","requires_exact_head_ci","Review V16 exact commit CI and restore/soak evidence"),
 ("data_rights","External data rights","blocked","No reviewed authorization supplied"),
 ("data_continuity","Real continuous data / clock","blocked","V15 bounded connections do not establish eight-hour continuous context"),
 ("external_paper","External paper feed","blocked","Synthetic-only runner; no approved external driver"),
 ("hft_native","Native execution parity","blocked","HFT 2.4.4 partial-fill accounting discrepancy; candidate patch research-only"),
 ("agents","Actual Claude/Codex runtime","blocked","Sanitized proposal schema only; runtime isolation not accepted"),
 ("deployment","Private Coolify staging","blocked","Compose candidate, no target VPS verification"),
 ("review","Independent audit and promotion","blocked","No external reviewer or fresh financial holdout")
]
def report():
    return {"version":"V16","scope":"private_synthetic_candidate","live_orders":False,"live_connected":False,
        "promotion_allowed":False,"release_approved":False,"hft_runtime":"excluded","gates":[{"id":i,"title":t,"state":s,"detail":d} for i,t,s,d in GATES]}
def install_release(app,auth):
    r=APIRouter(prefix="/api/release-v16",dependencies=[Depends(auth)])
    @r.get("/status")
    def status():return report()
    app.include_router(r)
