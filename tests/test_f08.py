import asyncio,unittest,tempfile,os
from pathlib import Path
from quant_studio.security_f08 import ApiAdmission,AuthFailures
from quant_studio.http_guard import BodyLimit
from scripts.setup_local import initialize,upgrade_secrets

class SecurityTests(unittest.IsolatedAsyncioTestCase):
    async def request(self,app,peer="127.0.0.1",path="/api/test",headers=()):
        sent=[]
        async def send(msg):sent.append(msg)
        async def receive():return {"type":"http.request","body":b"","more_body":False}
        await app({"type":"http","path":path,"method":"GET","client":(peer,1),"headers":list(headers)},receive,send)
        return sent[0]["status"]
    async def test_rate_and_forged_forwarded(self):
        async def ok(scope,receive,send):await send({"type":"http.response.start","status":200})
        clock=[0.]
        app=ApiAdmission(ok,per_peer=2,global_limit=4,clock=lambda:clock[0])
        self.assertEqual(await self.request(app),200)
        self.assertEqual(await self.request(app),200)
        self.assertEqual(await self.request(app,headers=[(b"x-forwarded-for",b"203.0.113.1")]),429)
        self.assertEqual(await self.request(app,path="/health"),200)
        clock[0]=61.
        self.assertEqual(await self.request(app),200)
    async def test_global_and_peer_capacity(self):
        async def ok(scope,receive,send):await send({"type":"http.response.start","status":200})
        app=ApiAdmission(ok,per_peer=4,global_limit=2,max_peers=2)
        self.assertEqual(await self.request(app,peer="a"),200)
        self.assertEqual(await self.request(app,peer="b"),200)
        self.assertEqual(await self.request(app,peer="c"),429)
        self.assertEqual(await self.request(app,peer="a"),429)
    async def test_concurrency_and_release(self):
        entered=asyncio.Event();release=asyncio.Event()
        async def wait(scope,receive,send):
            entered.set();await release.wait();await send({"type":"http.response.start","status":200})
        app=ApiAdmission(wait,concurrent=1)
        task=asyncio.create_task(self.request(app))
        await entered.wait()
        self.assertEqual(await self.request(app),503)
        release.set();self.assertEqual(await task,200)
        self.assertEqual(await self.request(app),200)
    async def test_body_timeout(self):
        sent=[]
        async def never():await asyncio.sleep(1)
        async def send(msg):sent.append(msg)
        async def forbidden(*args):raise AssertionError("Handler called")
        await BodyLimit(forbidden,body_timeout=.01)({"type":"http","method":"POST","headers":[]},never,send)
        self.assertEqual(sent[0]["status"],408)

class AuthTests(unittest.TestCase):
    def test_auth_failure_window(self):
        clock=[0.]
        f=AuthFailures(limit=2,clock=lambda:clock[0])
        self.assertEqual(f.check(False),401);self.assertEqual(f.check(True),200)
        self.assertEqual(f.check(False),401);self.assertEqual(f.check(True),429)
        clock[0]=61.;self.assertEqual(f.check(True),200)
    def test_upgrade_preserves(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);env=root/".env"
            env.write_text("DB_PASSWORD=old\nTERMINAL_PASSWORD=old2\n");env.chmod(0o600)
            self.assertTrue(upgrade_secrets(root))
            data=env.read_text()
            self.assertTrue(data.startswith("DB_PASSWORD=old\nTERMINAL_PASSWORD=old2\n"))
            self.assertFalse(upgrade_secrets(root));self.assertEqual(data,env.read_text())
            self.assertEqual(len(set(line.split("=",1)[1] for line in data.splitlines()[2:])),3)

class AgentPacketTests(unittest.TestCase):
    def test_role_scope(self):
        from scripts.agent_bundle_f08 import validate,build
        packet={'scope':'development_only','dataset_sha256':'a'*64,'sample_count':100,'cutoff_exclusive':3600000,'metrics':[]}
        self.assertEqual(validate('quant-researcher',packet),packet)
        with self.assertRaises(ValueError):validate('market-analyst',packet)
        with self.assertRaises(ValueError):validate('quant-researcher',packet|{'raw_data':[]})
        with tempfile.TemporaryDirectory() as d:
            p=build('quant-researcher',packet,Path(d)/'packet')
            self.assertEqual({x.name for x in p.iterdir()},{'AGENTS.md','CLAUDE.md','summary.json'})
            with self.assertRaises(FileExistsError):build('quant-researcher',packet,p)
