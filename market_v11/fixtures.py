"""Nine-hour fictional markets; 2s cadence, explicit shock and recovery."""
from decimal import Decimal as D
from market_v8.events import NS,Envelope
from market_v8.book import crc
from market_v8.store import Writer,MAX_ROWS
from market_v8.pipeline import check_root_budget

START=1700006400*NS # divisible by four-hour UTC interval
def scenario(symbol,seconds=32400):
    if seconds%2 or not 2<=seconds<=32400:raise ValueError("Invalid synthetic duration")
    env=Envelope("synthetic_fixture",symbol);rows=[env.make("start",START,{"reason":"connected"})];old_b=old_a=None
    scale=D(100 if symbol=="BTC/USD" else 10)
    for i in range(0,seconds,2):
        t=START+i*NS
        minute=D(i//60)
        # Slow drift, then range, then opposite local regimes in final hour.
        if i<28800:factor=D(1)+minute*D(".0001")
        else:
            m=(i-28800)//60
            if m<15:factor=D("1.048")+D(m)*D(".0008")
            elif m<30:factor=D("1.060")+D((m%4)-2)*D(".001")
            elif m<45:factor=D("1.060")-D(m-30)*D(".001")
            else:factor=D("1.045")+D(m-45)*D(".001")
            if symbol=="ETH/USD":factor=D("2.096")-factor
            # Independent fictional 20s drop/recovery around minute 50.
            shock=i-(28800+50*60)
            if 0<=shock<10:factor-=D(shock+2)*D(".005")
            elif 10<=shock<20:factor-=D(20-shock)*D(".005")
        p=(scale*factor).quantize(D(".0001"));w=(p*D(".0002")).quantize(D(".0001"))
        bid,ask=str(p-w),str(p+w)
        bullish=symbol=="BTC/USD" or i%120<60
        bids=[[bid,"100.0000" if bullish else "50.0000"]];asks=[[ask,"50.0000" if bullish else "100.0000"]]
        change={"bids":bids,"asks":asks} if i==0 else {"bids":[[old_b,"0"],*bids],"asks":[[old_a,"0"],*asks]}
        rows.append(env.make("book_snapshot" if i==0 else "book_update",t+10_000_000,{**change,"checksum":crc(asks,bids)},t))
        old_b,old_a=bid,ask
        at=t+600_000_000
        rows.append(env.make("trade",at+3_000_000,{"trade_id":i//2,"price":str(p),
            "qty":"0.5000" if 31800<=i<31822 else "0.1000","side":"buy" if bullish else "sell"},at))
    rows.append(env.make("end",START+seconds*NS,{"reason":"completed"}));return rows

def archive_demo(root):
    paths=[]
    for symbol in ("BTC/USD","ETH/USD"):
        events=scenario(symbol)
        writer=Writer(check_root_budget(root),events[0]["session"])
        try:
            for i in range(0,len(events),MAX_ROWS):writer.append(events[i:i+MAX_ROWS])
        finally:writer.close()
        paths.append(writer.path)
    return paths
