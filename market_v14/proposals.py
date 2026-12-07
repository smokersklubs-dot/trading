"""Sanitized proposal handoff. No external model execution or write authority."""
import re
from .policy import validate,SPACE
from market_v9.journal import digest
ROLES=("quant-researcher","strategy-optimizer")
def packet(report,role):
    if role not in ROLES:raise ValueError("Unsupported proposal role")
    if report.get("mode")!="offline_strategy_research" or report.get("source")!="synthetic_fixture":raise ValueError("Synthetic report only")
    plan={k:report[k] for k in ("engine","config","inputs","as_of_ns")}
    if digest(plan)!=report["id"]:raise ValueError("Plan mismatch")
    # No raw prices, manifests, paths, forward metrics, reserved data, credentials or runtime access.
    return {"schema":1,"role":role,"plan_id":report["id"],"scope":"development_only_synthetic",
        "space":SPACE,"development_top":[{k:r[k] for k in ("policy","score","development_eligible","development")} for r in report["development_top"]],
        "instruction":"Return one JSON proposal with schema, plan_id, policy, rationale. Use only declared policy fields. No approval or execution."}
def review(proposal,report):
    if report.get("mode")!="offline_strategy_research" or report.get("source")!="synthetic_fixture":raise ValueError("Synthetic report only")
    if not isinstance(proposal,dict) or set(proposal)!={"schema","plan_id","policy","rationale"} or type(proposal["schema"]) is not int or proposal["schema"]!=1:raise ValueError("Invalid proposal schema")
    if proposal["plan_id"]!=report["id"] or not re.fullmatch(r"[a-f0-9]{64}",proposal["plan_id"]):raise ValueError("Proposal plan mismatch")
    p=validate(proposal["policy"]);r=proposal["rationale"]
    if not isinstance(r,str) or not 1<=len(r.strip())<=500:raise ValueError("Invalid rationale")
    return {"proposal_id":digest(proposal),"plan_id":report["id"],"policy":p,"status":"human_review_required",
      "execution_allowed":False,"promotion_allowed":False,"note":"Schema check only; not approval, model authentication or evidence of improved performance."}
