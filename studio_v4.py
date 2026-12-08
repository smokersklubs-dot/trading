"""Local-only V4 UI. No external API or live orders from browser."""
import json
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from quant_studio.advanced import fixture,features
from quant_studio.lab import flat,ranking,regimes,run,optimize
from quant_studio.agents import diagnostics

BARS=fixture()
@lru_cache(maxsize=1)
def overview():
    r=ranking(BARS); provenance={"source":"synthetic fixture"}
    return {"source":provenance,"indicators":features(BARS),"fields":list(flat(BARS)),
            "closes":[b.close for b in BARS],"ranking":r,"regimes":regimes(BARS),
            "diagnostics":diagnostics(r,provenance)}
class Handler(BaseHTTPRequestHandler):
    def send_data(self,data,kind="application/json",status=200):
        if kind=="application/json": data=json.dumps(data,allow_nan=False).encode()
        self.send_response(status);self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path=="/": self.send_data((Path(__file__).parent/"prototype"/"studio_v4.html").read_bytes(),"text/html; charset=utf-8")
        elif self.path=="/api/overview": self.send_data(overview())
        else: self.send_error(404)
    def do_POST(self):
        if self.path!="/api/research": self.send_error(404);return
        if self.headers.get("Origin")!="http://127.0.0.1:8766" or self.headers.get("Host")!="127.0.0.1:8766":
            self.send_error(403);return
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=4096 or self.headers.get_content_type()!="application/json": raise ValueError("Invalid request")
            data=json.loads(self.rfile.read(n))
            if set(data)!={"entry","exit","period","optimize"} or type(data["optimize"]) is not bool: raise ValueError("Invalid fields")
            entry,exit=data["entry"],data["exit"]
            r=optimize(BARS,entry,exit) if data["optimize"] else run(BARS,entry=entry,exit=exit,period=data["period"])
            self.send_data(r)
        except (ValueError,TypeError,KeyError,OverflowError) as e:
            self.send_data({"error":"Invalid research request: "+str(e)[:200]},status=400)
if __name__=="__main__":
    print("V4 synthetic studio: http://127.0.0.1:8766")
    HTTPServer(("127.0.0.1",8766),Handler).serve_forever()
