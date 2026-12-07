"""Actual short smoke of the observer against disposable private CI stack."""
import os
from scripts.soak_v16 import client,run
assert os.environ.get("CI")=="true"
r=run(client(os.environ["TERMINAL_PASSWORD"]),"closure-soak-ci.jsonl",30,5)
assert r["result"]=="passed" and r["elapsed_seconds"]>=30
print("CLOSURE_SOAK_SHORT_OK",r["samples"],r["elapsed_seconds"])
