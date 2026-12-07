import unittest
from scripts.soak_v16 import check_sample
class SoakTests(unittest.TestCase):
    def setUp(self):
        self.paper={"heartbeat":"fresh","age_seconds":.3,"report":{"session":"test","manifest_sha256":"testhash","cursor":1,"revision":1,"status":"running","global_halt":False,"equity":"10000","live_orders":False,"live_connected":False,"provider_authorized":False,"execution_allowed":False}}
        self.security={"database_role":"sklubs_app","monitor":{"state":"healthy"},"worker":{"state":"idle"},"expired_jobs":0}
        self.release={"release_approved":False,"hft_runtime":"excluded","live_orders":False}
    def test_monotonic_and_fences(self):
        a=check_sample(self.paper,self.security,self.release)
        self.paper["report"]["cursor"]=2
        b=check_sample(self.paper,self.security,self.release,a)
        with self.assertRaises(ValueError):check_sample(self.paper|{"heartbeat":"stale"},self.security,self.release,b)
        with self.assertRaises(ValueError):check_sample(self.paper,self.security|{"expired_jobs":1},self.release,b)
        self.paper["report"]["cursor"]=0
        with self.assertRaises(ValueError):check_sample(self.paper,self.security,self.release,b)
    def test_completion_cannot_change(self):
        self.paper["report"]["status"]="completed"
        a=check_sample(self.paper,self.security,self.release)
        self.paper["report"]["equity"]="9999"
        with self.assertRaises(ValueError):check_sample(self.paper,self.security,self.release,a)
