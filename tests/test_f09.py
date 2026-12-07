import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts.local_f09 import project,read_secrets,clean_env,SECRET_KEYS
from scripts.setup_local import initialize
from scripts.accept_local_f09 import digest,NoRedirect,require

class LocalAcceptanceTests(unittest.TestCase):
    def test_project_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            self.assertEqual(project(root),project(root/"."))
            self.assertNotEqual(project(root),project(root/"other"))
    def test_secrets_and_nonoverwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);initialize(root);before=read_secrets(root)
            self.assertEqual(set(before),set(SECRET_KEYS))
            self.assertEqual(len(set(before.values())),5)
            initialize(root);self.assertEqual(read_secrets(root),before)
            with (root/".env").open("a") as f:f.write("DB_PASSWORD=duplicate\n")
            with self.assertRaises(ValueError):read_secrets(root)
    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);initialize(root);(root/".env").rename(root/"original");(root/".env").symlink_to(root/"original")
            with self.assertRaises(ValueError):read_secrets(root)
    def test_env_override_removed(self):
        with patch.dict(os.environ,{"COMPOSE_PROJECT_NAME":"other","DOCKER_HOST":"tcp://example","DB_PASSWORD":"secret","DATABASE_URL":"secret","PATH":"test"}):
            env=clean_env()
            self.assertEqual(env["PATH"],"test")
            self.assertFalse(set(env)&{"COMPOSE_PROJECT_NAME","DOCKER_HOST","DB_PASSWORD","DATABASE_URL"})
    def test_integrity(self):
        self.assertEqual(digest({"a":1,"b":2}),digest({"b":2,"a":1}))
        self.assertNotEqual(digest({"a":1}),digest({"a":2}))
        self.assertIsNone(NoRedirect().redirect_request(None,None,None,None,None,None))
        with self.assertRaises(ValueError):require(False,"blocked")

    def test_synthetic_agent_probe(self):
        from scripts.agent_acceptance_f09 import fixture,expected,verify
        from scripts.agent_bundle_f08 import ROLES
        for role in ROLES:
            answer=expected(role,fixture(role))
            self.assertTrue(verify(role,answer)["synthetic_response_matches"])
            self.assertFalse(verify(role,answer)["model_identity_verified"])
            with self.assertRaises(ValueError):verify(role,answer|{"halt_count":True})
            with self.assertRaises(ValueError):verify(role,answer|{"decision":"approved"})
