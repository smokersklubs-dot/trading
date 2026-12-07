"""Emit reproducible SYNTHETIC-only evidence; never real results."""
import json
from pathlib import Path
from market_v18.alpha import digest
from market_v20.tournament import run
from tests_v20.test_tournament import fixture,spec,known_effect
def main():
    result={}
    for name,f in (("mixed_fixture",fixture),("engineered_effect_fixture",known_effect)):
        r=f();p=spec(r);a=run(p,digest(p),r,synthetic=True);result[name]=a
        print(json.dumps({"fixture":name,"source":a["source"],"development_candidates":len(a["development"]),"selected_bots":len(a["selected"]),"forward_candidates":len(a["forward_selected_only"]),"ensemble_gate":a["ensemble"]["gate"]["status"],"execution_allowed":False}))
    Path("v20-synthetic-tournament.json").write_text(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
