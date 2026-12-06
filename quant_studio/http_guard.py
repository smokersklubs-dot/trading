"""Bound actual request bytes before any research handler reads JSON."""
import json,asyncio,time

class BodyLimit:
    def __init__(self, app, limit=32768, body_timeout=10):
        self.app, self.limit, self.body_timeout = app, limit, body_timeout

    async def __call__(self, scope, receive, send):
        if scope["type"]!="http" or scope["method"] not in {"POST","PUT","PATCH","DELETE"}:
            return await self.app(scope,receive,send)
        async def reject(status,detail):
            raw=json.dumps({"detail":detail}).encode()
            await send({"type":"http.response.start","status":status,"headers":[(b"content-type",b"application/json"),(b"content-length",str(len(raw)).encode()),(b"cache-control",b"no-store")]})
            await send({"type":"http.response.body","body":raw})
        headers=[v for k,v in scope.get("headers",[]) if k.lower()==b"content-length"]
        declared=None
        if headers:
            if len(headers)!=1 or not headers[0].isdigit() or len(headers[0])>20:
                return await reject(400,"Invalid Content-Length")
            declared=int(headers[0])
            if declared>self.limit: return await reject(413,"Request too large")
        buffer=bytearray()
        deadline=time.monotonic()+self.body_timeout
        while True:
            try:msg=await asyncio.wait_for(receive(),timeout=max(0,deadline-time.monotonic()))
            except TimeoutError:return await reject(408,"Request body timed out")
            if msg["type"]=="http.disconnect": return
            if msg["type"]!="http.request": return await reject(400,"Invalid request")
            chunk=msg.get("body",b"")
            if len(buffer)+len(chunk)>self.limit: return await reject(413,"Request too large")
            buffer.extend(chunk)
            if not msg.get("more_body",False): break
        if declared is not None and declared!=len(buffer):
            return await reject(400,"Invalid Content-Length")
        sent=False
        async def replay():
            nonlocal sent
            if sent: return await receive()
            sent=True
            return {"type":"http.request","body":bytes(buffer),"more_body":False}
        return await self.app(scope,replay,send)
