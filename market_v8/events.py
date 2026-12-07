"""Versioned normalized events, UTC nanoseconds and lossless decimal text."""
import calendar,datetime as dt,json,re,uuid
from decimal import Decimal
SYMBOLS=("BTC/USD","ETH/USD")
SOURCES=("synthetic_fixture","kraken")
KINDS=("start","end","gap","trade","book_snapshot","book_update")
NS=1_000_000_000

def canonical(x):
    return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def decimal_text(v,zero=False):
    if not isinstance(v,(str,Decimal,int)) or isinstance(v,bool):raise ValueError("Decimal text required")
    s=str(v)
    if len(s)>64 or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,2})?",s):raise ValueError("Invalid decimal")
    d=Decimal(s)
    if not d.is_finite() or d<0 or (not zero and d==0) or d>Decimal("1e15") or d.as_tuple().exponent < -18:
        raise ValueError("Decimal outside supported precision")
    return format(d,"f")

def timestamp_ns(s):
    if not isinstance(s,str):raise ValueError("Missing UTC timestamp")
    m=re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z",s)
    if not m:raise ValueError("Expected RFC3339 UTC timestamp")
    t=dt.datetime.strptime(m[1],"%Y-%m-%dT%H:%M:%S")
    value=calendar.timegm(t.utctimetuple())*NS+int((m[2] or "").ljust(9,"0"))
    if not 0<=value<2**63:raise ValueError("Timestamp out of range")
    return value

def check(e):
    if set(e)!={"schema","source","symbol","session","seq","kind","event_ns","recv_ns","payload"} or type(e["schema"]) is not int or e["schema"]!=1:
        raise ValueError("Invalid envelope")
    if e["source"] not in SOURCES or e["symbol"] not in SYMBOLS or e["kind"] not in KINDS:raise ValueError("Invalid event identity")
    if not isinstance(e["session"],str) or str(uuid.UUID(e["session"]))!=e["session"]:raise ValueError("Invalid session")
    if type(e["seq"]) is not int or not 1<=e["seq"]<2**63:raise ValueError("Invalid local sequence")
    if type(e["recv_ns"]) is not int or not 0<=e["recv_ns"]<2**63:raise ValueError("Invalid observation time")
    t=e["event_ns"]
    if t is not None and (type(t) is not int or not 0<=t<2**63):raise ValueError("Invalid exchange time")
    p=e["payload"]
    if not isinstance(p,dict):raise ValueError("Invalid payload")
    if e["kind"]=="trade":
        if set(p)!={"trade_id","price","qty","side"} or t is None or p["side"] not in ("buy","sell"):raise ValueError("Invalid trade")
        if type(p["trade_id"]) is not int or not 0<=p["trade_id"]<2**63:raise ValueError("Trade ID required")
        for k in ("price","qty"):
            if not isinstance(p[k],str) or decimal_text(p[k])!=p[k]:raise ValueError("Invalid decimal encoding")
    elif e["kind"].startswith("book_"):
        if set(p)!={"bids","asks","checksum"} or type(p["checksum"]) is not int or not 0<=p["checksum"]<2**32:raise ValueError("Invalid book")
        for side in ("bids","asks"):
            if not isinstance(p[side],list) or len(p[side])>1000:raise ValueError("Book message too large")
            for level in p[side]:
                if not isinstance(level,list) or len(level)!=2 or not all(isinstance(v,str) for v in level):raise ValueError("Invalid book level")
                if decimal_text(level[0])!=level[0] or decimal_text(level[1],True)!=level[1]:raise ValueError("Invalid book decimal")
    else:
        if t is not None or set(p)!={"reason"} or p["reason"] not in ("connected","completed","disconnect","timeout","invalid_data","clock_skew","storage_failure","stopped"):
            raise ValueError("Invalid control marker")
    return e

class Envelope:
    def __init__(self,source,symbol,session=None):
        self.source,self.symbol,self.session=source,symbol,session or str(uuid.uuid4())
        self.seq=0
    def make(self,kind,recv_ns,payload,event_ns=None):
        e=check({"schema":1,"source":self.source,"symbol":self.symbol,"session":self.session,
                 "seq":self.seq+1,"kind":kind,"event_ns":event_ns,"recv_ns":recv_ns,"payload":payload})
        self.seq+=1
        return e

def normalize(msg,env,recv_ns):
    """Provider message -> normalized rows. No order or private endpoints."""
    if not isinstance(msg,dict):raise ValueError("Invalid message")
    if msg.get("method")=="subscribe":
        if msg.get("success") is not True:raise ValueError("Subscription rejected")
        return []
    channel=msg.get("channel")
    if channel in ("heartbeat","status"):return []
    if channel not in ("trade","book") or msg.get("type") not in ("snapshot","update"):
        raise ValueError("Unexpected public message")
    rows=msg.get("data")
    if not isinstance(rows,list) or not 1<=len(rows)<=1000:raise ValueError("Invalid batch")
    out=[]
    for r in rows:
        if r.get("symbol")!=env.symbol:raise ValueError("Unexpected symbol")
        t=timestamp_ns(r["timestamp"]) if r.get("timestamp") else None
        if channel=="trade":
            if msg["type"]!="update":raise ValueError("Trade snapshot not requested")
            p={"trade_id":r["trade_id"],"price":decimal_text(r["price"]),"qty":decimal_text(r["qty"]),"side":r["side"]}
            out.append(env.make("trade",recv_ns,p,t))
        else:
            p={side:[[decimal_text(x["price"]),decimal_text(x["qty"],True)] for x in r[side]] for side in ("asks","bids")}
            p["checksum"]=r["checksum"]
            out.append(env.make("book_"+msg["type"],recv_ns,p,t))
    return out
