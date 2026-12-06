import argparse
import json
from math import sin
from paper_engine import Candle, simulate

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--public",action="store_true",help="Fetch public OHLCV, never place orders")
    args=parser.parse_args()
    if args.public:
        from market_data import fetch_closed
        candles,interval=fetch_closed()
        source="Kraken public BTC/EUR 1h"
    else:
        candles=[Candle(i*3600000,100+i*.08+4*sin(i/8),100+(i+1)*.08+4*sin((i+1)/8)) for i in range(200)]
        interval=3600000
        source="synthetic fixture"
    print(json.dumps({"source":source,**simulate(candles,interval=interval)},indent=2))
if __name__=="__main__":
    main()
