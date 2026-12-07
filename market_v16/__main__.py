import argparse,json
from .segments import Epoch
from .collector import capture
from .bridge import dense_fixture,replay
from .tail import Consumer
def main():
    p=argparse.ArgumentParser(description="V16 segmented capture and synthetic replay")
    p.add_argument("--root",required=True);p.add_argument("--quota-gib",type=int,default=8)
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("capture");a.add_argument("--symbol",choices=["BTC/USD","ETH/USD"],required=True);a.add_argument("--seconds",type=int,required=True);a.add_argument("--confirm-authorized",action="store_true")
    sub.add_parser("recover");sub.add_parser("verify");sub.add_parser("demo");sub.add_parser("paper-demo")
    a=sub.add_parser("tail-demo");a.add_argument("--state",required=True)
    a=p.parse_args()
    if a.cmd=="capture":
        if not a.confirm_authorized:p.error("Explicit reviewed authorization required")
        result=capture(a.root,a.symbol,a.seconds,a.quota_gib)
    elif a.cmd=="tail-demo":
        with Consumer(a.root,a.state) as c:
            while c.step():pass
            result=c.report()
    else:
        with Epoch(a.root,a.quota_gib) as epoch:
            if a.cmd=="demo":
                if epoch.meta() is not None:raise ValueError("Use a new demo directory")
                batch=[]
                for e in dense_fixture():
                    batch.append(e)
                    if len(batch)==1024:epoch.append(batch);epoch.flush();batch=[]
                if batch:epoch.append(batch)
                epoch.flush(force=True);result=replay(epoch)
            elif a.cmd=="recover":result=epoch.recover()
            elif a.cmd=="paper-demo":result=replay(epoch)
            else:result={"meta":epoch.meta(),"verified_events":sum(1 for _ in epoch.iter_verified())}
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
