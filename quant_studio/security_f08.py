"""Local single-process API admission control. Never trust forwarded client IPs."""
import asyncio,json,time
from collections import OrderedDict,deque

class ApiAdmission:
    def __init__(self,app,window=60,per_peer=180,global_limit=360,concurrent=8,max_peers=1024,clock=time.monotonic):
        self.app,self.window,self.per_peer,self.global_limit=app,window,per_peer,global_limit
        self.concurrent,self.max_peers,self.clock=concurrent,max_peers,clock
        self.peers=OrderedDict();self.all=deque();self.active=0;self.rejected=0
    def trim(self,q,now):
        while q and now-q[0]>=self.window:q.popleft()
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http" or not scope["path"].startswith("/api/"):
            return await self.app(scope,receive,send)
        now=self.clock();self.trim(self.all,now)
        peer=(scope.get("client") or ("unknown",0))[0]
        q=self.peers.get(peer)
        if q is None:
            # Do not evict an active bucket to let a client reset its limit.
            for k,v in list(self.peers.items()):
                self.trim(v,now)
                if not v:del self.peers[k]
            if len(self.peers)>=self.max_peers:return await self.reject(send,429)
            q=deque();self.peers[peer]=q
        self.trim(q,now)
        if len(q)>=self.per_peer or len(self.all)>=self.global_limit:return await self.reject(send,429)
        if self.active>=self.concurrent:return await self.reject(send,503)
        q.append(now);self.all.append(now);self.active+=1
        try:return await self.app(scope,receive,send)
        finally:self.active-=1
    async def reject(self,send,status):
        self.rejected+=1
        raw=json.dumps({"detail":"API capacity reached; retry later"}).encode()
        await send({"type":"http.response.start","status":status,"headers":[(b"content-type",b"application/json"),(b"cache-control",b"no-store"),(b"retry-after",b"60"),(b"x-content-type-options",b"nosniff")]})
        await send({"type":"http.response.body","body":raw})

class AuthFailures:
    """Single process, single operator; only failed attempts count. Success never resets a bucket."""
    def __init__(self,limit=8,window=60,clock=time.monotonic):
        import threading
        self.limit,self.window,self.clock=limit,window,clock
        self.lock=threading.Lock();self.failures=deque()
    def check(self,valid):
        with self.lock:
            now=self.clock()
            while self.failures and now-self.failures[0]>=self.window:self.failures.popleft()
            if len(self.failures)>=self.limit:return 429
            if valid:return 200
            self.failures.append(now);return 401
