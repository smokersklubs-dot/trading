"""Read-only local server preflight; no remote connection or secret output."""
import json,shutil,subprocess
from scripts.local_f09 import ROOT,docker_check
def inspect(root=ROOT):
    r=docker_check(root)
    sync="unknown"
    if shutil.which("timedatectl"):
        try:
            s=subprocess.check_output(["timedatectl","show","-p","NTPSynchronized","--value"],text=True,timeout=10,stderr=subprocess.DEVNULL).strip()
            if s in ("yes","no"):sync=s
        except (OSError,subprocess.SubprocessError):pass
    return {"scope":"read_only_target_preflight",**r,"ntp_sync_reported":sync,
        "clock_offset_measured":False,"provider_authorized":False,"deployment_verified":False,
        "note":"Host-reported synchronization is not a measured offset. Review Docker mount filesystem, capacity and generated Compose separately."}
if __name__=="__main__":print(json.dumps(inspect(),indent=2))
