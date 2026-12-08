"""Apply a narrow upstream-inspired research patch to a verified disposable clone."""
import argparse,subprocess
from pathlib import Path
COMMIT="a244a14250b42d97fc305569c93c4117cd5e1dff"
CHANGES=(
 ("hftbacktest/src/backtest/proc/local.rs","adc48e25edc9d453f714956fbe119a36f1760657","if order.status == Status::Filled {","if matches!(order.status, Status::Filled | Status::PartiallyFilled) && order.req != Status::Rejected && order.exec_qty > 0.0 {",1),
 ("hftbacktest/src/backtest/proc/l3_local.rs","c9afcac6ce7c589205eab2cca068a5afddfedb1d","if order.status == Status::Filled {","if matches!(order.status, Status::Filled | Status::PartiallyFilled) && order.req != Status::Rejected && order.exec_qty > 0.0 {",1),
 ("hftbacktest/src/backtest/proc/partialfillexchange.rs","be57af6ae39818dd8f7ac7b46c29ecc7073721ba","filled_qty > order.leaves_qty","filled_qty >= order.leaves_qty",2),
)
def patch(root):
    root=Path(root).resolve()
    def git(*args):return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
    if git("rev-parse","HEAD")!=COMMIT or git("status","--porcelain"):raise ValueError("Expected clean pinned HFT source")
    for path,sha,old,new,count in CHANGES:
        p=root/path
        if p.is_symlink() or git("hash-object",path)!=sha:raise ValueError("Upstream blob mismatch")
        if p.read_text().count(old)!=count:raise ValueError("Patch anchor mismatch")
    for path,sha,old,new,count in CHANGES:
        p=root/path;p.write_text(p.read_text().replace(old,new))
    print("V16_HFT_PATCH_APPLIED research candidate only")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("checkout");args=p.parse_args();patch(args.checkout)
