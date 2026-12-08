"""Local-only standard-library studio; start with python studio_server.py."""
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from quant_studio.research import report

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path=="/":
            data=(Path(__file__).parent/"prototype"/"studio.html").read_bytes()
            kind="text/html; charset=utf-8"
        elif self.path=="/api/report":
            data=json.dumps(report(),allow_nan=False).encode()
            kind="application/json"
        else:
            self.send_error(404); return
        self.send_response(200)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers(); self.wfile.write(data)

if __name__=="__main__":
    print("Local synthetic research studio: http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1",8765),Handler).serve_forever()
