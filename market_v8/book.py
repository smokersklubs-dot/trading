"""Kraken depth-10 L2. Checksum covers the ten best levels on each side."""
from decimal import Decimal
import zlib

def digits(text):
    return text.replace(".","").lstrip("0")

def crc(asks,bids):
    a=sorted(asks,key=lambda x:Decimal(x[0]))[:10]
    b=sorted(bids,key=lambda x:Decimal(x[0]),reverse=True)[:10]
    return zlib.crc32("".join(digits(p)+digits(q) for p,q in a+b).encode()) & 0xffffffff

class Book:
    def __init__(self):
        self.valid=False;self.asks={};self.bids={};self.verified=0;self.failures=0
    def invalidate(self):
        self.valid=False;self.asks={};self.bids={}
    def levels(self,side):
        return [v for _,v in sorted(getattr(self,side).items(),reverse=side=="bids")]
    def apply(self,e):
        if e["kind"] in ("start","gap","end"):
            self.invalidate();return
        if not e["kind"].startswith("book_"):return
        try:
            if e["kind"]=="book_snapshot":
                self.invalidate()
            elif not self.valid:raise ValueError("Fresh snapshot required")
            for side in ("asks","bids"):
                current=getattr(self,side)
                # Process updates in their original message order, including repeated price levels.
                for p,q in e["payload"][side]:
                    k=Decimal(p)
                    if Decimal(q)==0:current.pop(k,None)
                    else:current[k]=[p,q]
                keys=sorted(current,reverse=side=="bids")[:10]
                setattr(self,side,{k:current[k] for k in keys})
            a,b=self.levels("asks"),self.levels("bids")
            if not a or not b or Decimal(a[0][0])<=Decimal(b[0][0]):raise ValueError("Empty or crossed book")
            if crc(a,b)!=e["payload"]["checksum"]:raise ValueError("Book checksum mismatch")
            self.valid=True;self.verified+=1
        except (ValueError,TypeError,KeyError):
            self.invalidate();self.failures+=1;raise
