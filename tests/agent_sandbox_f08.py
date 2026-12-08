"""CI-only isolation probe, not Claude/Codex execution. Six minimal role packets."""
import os,subprocess,tempfile,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.agent_bundle_f08 import ROLES,build
PROBE="""import os,json
from pathlib import Path
p=Path('/input')
assert {x.name for x in p.iterdir()}=={'AGENTS.md','CLAUDE.md','summary.json'}
assert json.loads((p/'summary.json').read_text())['scope'] in {'development_only','audit_only'}
assert set(os.listdir('/sys/class/net'))=={'lo'}
assert not any(k in os.environ for k in ('DATABASE_URL','DB_PASSWORD','TERMINAL_PASSWORD','OPENAI_API_KEY','ANTHROPIC_API_KEY'))
assert os.getuid()!=0
assert not Path('/app/.git').exists() and not Path('/app/.env').exists()
for path in ('/input/probe','/app/probe'):
 try:
  Path(path).write_text('must fail')
 except OSError:pass
 else:raise AssertionError('Writable input or application')
print('F08_ISOLATION_OK')
"""
def main():
    if os.environ.get("CI")!="true":raise RuntimeError("Run only in disposable CI")
    image=subprocess.check_output(["docker","compose","images","-q","terminal"],text=True).strip().splitlines()[0]
    with tempfile.TemporaryDirectory() as d:
        for role,(scope,_) in ROLES.items():
            packet=build(role,{"scope":scope,"dataset_sha256":"a"*64,"sample_count":120,"cutoff_exclusive":3600000,
              "metrics":[{"strategy":"demo","return_pct":0.,"drawdown_pct":0.,"halted":False}]},Path(d)/role)
            output=subprocess.check_output(["docker","run","--rm","--pull","never","--network","none","--read-only",
                "--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","32","--memory","128m","--cpus",".5",
                "--user",f"{os.getuid()}:{os.getgid()}","--mount",f"type=bind,source={packet},target=/input,readonly",
                image,"python","-c",PROBE],text=True,timeout=30)
            assert "F08_ISOLATION_OK" in output
            print("F08_ROLE_ISOLATION_OK",role)
if __name__=="__main__":main()
