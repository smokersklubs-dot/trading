"""No external calls. Only catalog and explicitly fictional demonstration."""
import argparse
import json
from .alpha import catalog,demo,FENCES

def main():
    parser=argparse.ArgumentParser(description="V18 isolated synthetic alpha research")
    parser.add_argument("command",choices=("catalog","demo"))
    args=parser.parse_args()
    output={"hypotheses":catalog(),**FENCES} if args.command=="catalog" else demo()
    print(json.dumps(output,indent=2,allow_nan=False))

if __name__=="__main__":
    main()
