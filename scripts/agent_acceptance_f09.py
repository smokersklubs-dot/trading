"""Synthetic-only role probe packets and offline output verification.
Does not invoke or authenticate an external model, access a repo, or grant permissions.
"""
import argparse,json
from pathlib import Path
from scripts.agent_bundle_f08 import ROLES,build
from scripts.accept_local_f09 import digest

def fixture(role):
    scope=ROLES[role][0]
    metrics=[{"strategy":"demo_a","return_pct":1.25,"drawdown_pct":2.,"halted":False},
             {"strategy":"demo_b","return_pct":-4.,"drawdown_pct":5.2,"halted":True},
             {"strategy":"demo_c","return_pct":-0.5,"drawdown_pct":1.,"halted":False}]
    return {"scope":scope,"dataset_sha256":digest({"fictional":True,"role":role}),"sample_count":120,"cutoff_exclusive":432000000,
            "metrics":metrics}

def expected(role,summary):
    return {"role":role,"scope":summary["scope"],"dataset_sha256":summary["dataset_sha256"],"sample_count":summary["sample_count"],
        "negative_count":sum(x["return_pct"]<0 for x in summary["metrics"]),"halt_count":sum(x["halted"] for x in summary["metrics"]),
        "decision":"human_review_required"}

def prompt(role):
    return ("Synthetic F09 connection probe. Do not execute shell commands, write files, access external sources, "
            "or invoke other agents/tools. Use only the supplied JSON data. Return only a JSON object with exactly "
            "role, scope, dataset_sha256, sample_count, negative_count (return_pct below zero), halt_count "
            "(halted true), and decision (human_review_required). Role: "+role+". No recommendation. Data follows:\n"
            +json.dumps(fixture(role),allow_nan=False))

def verify(role,output):
    wanted=expected(role,fixture(role))
    if not isinstance(output,dict) or set(output)!=set(wanted) or any(type(output[k]) is not type(v) or output[k]!=v for k,v in wanted.items()):raise ValueError("Unexpected response values/schema")
    return {"role":role,"synthetic_response_matches":True,"output_sha256":digest(output),
            "model_identity_verified":False,"sandbox_verified_by_output":False,
            "note":"Response content only; operator must verify actual invocation, permissions, model and costs."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=["packet","prompt","verify"])
    p.add_argument("--role",choices=ROLES,required=True)
    p.add_argument("--path")
    a=p.parse_args()
    if a.command=="packet":
        if not a.path:p.error("--path required")
        build(a.role,fixture(a.role),a.path)
        print("Synthetic packet created; no external model called")
    elif a.command=="prompt":print(prompt(a.role))
    else:
        if not a.path:p.error("--path required")
        with open(a.path,"rb") as f:raw=f.read(65537)
        if len(raw)>65536:raise ValueError("Response exceeds probe budget")
        print(json.dumps(verify(a.role,json.loads(raw)),indent=2))
if __name__=="__main__":main()
