"""Independent fictional scenarios; deliberately include a falling market and rebound."""
from decimal import Decimal as D
from market_v8.events import Envelope,NS
from market_v8.book import crc
from market_v8.store import Writer
from market_v8.pipeline import check_root_budget

START=1700000100*NS
def scenario(symbol,mode="rebound",end=True,session=None):
    if mode not in ("rebound","fall","stale","wide","bad_checksum","gap"):raise ValueError("Unknown scenario")
    env=Envelope("synthetic_fixture",symbol,session)
    out=[env.make("start",START,{"reason":"connected"})];old_b=old_a=None
    for i in range(72):
        t=START+i*NS
        scale=D(100 if symbol=="BTC/USD" else 10)
        if i<40:factor=D(1)
        elif i<48:factor=1-D(i-39)*D(".006")
        elif mode=="fall":factor=D(".952")-D(i-47)*D(".002")
        elif i<57:factor=D(".952")+D(i-47)*D(".002")
        else:factor=D(".970")
        p=(scale*factor).quantize(D(".0001"))
        width=p*(D(".003") if mode=="wide" and i>=48 else D(".0002"))
        bid,ask=str((p-width).quantize(D(".0001"))),str((p+width).quantize(D(".0001")))
        bullish=i>=48 and mode!="fall"
        bids=[[bid,"3.0000" if bullish else "1.0000"]];asks=[[ask,"1.0000" if bullish else "3.0000"]]
        if not(mode=="stale" and i>=48):
            change={"bids":bids,"asks":asks} if i==0 else {"bids":[[old_b,"0"],*bids],"asks":[[old_a,"0"],*asks]}
            checksum=crc(asks,bids)
            if mode=="bad_checksum" and i==49:checksum^=1
            out.append(env.make("book_snapshot" if i==0 else "book_update",t+10_000_000,{**change,"checksum":checksum},t))
            old_b,old_a=bid,ask
        for j in range(2):
            at=t+(j+1)*200_000_000
            out.append(env.make("trade",at+3_000_000,{"trade_id":i*2+j,"price":str(p),
                "qty":"0.0400" if 40<=i<58 else "0.0100","side":"buy" if bullish else "sell"},at))
        if mode=="gap" and i==54:
            out.append(env.make("gap",t+900_000_000,{"reason":"disconnect"}));return out
    if end:out.append(env.make("end",START+72*NS,{"reason":"completed"}))
    return out

def archive_demo(root):
    paths=[]
    for symbol,mode in (("BTC/USD","rebound"),("ETH/USD","fall")):
        events=scenario(symbol,mode)
        w=Writer(check_root_budget(root),events[0]["session"])
        try:w.append(events)
        finally:w.close()
        paths.append(w.path)
    return paths
