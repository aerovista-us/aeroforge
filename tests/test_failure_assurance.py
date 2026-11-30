import pathlib
import sys
import unittest
from unittest.mock import patch
import subprocess
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/"scripts"))
import forge_failure_assurance as f

class FaultTests(unittest.TestCase):
    def state(self,code=137,oom=False):
        return {"Running":False,"Status":"exited","ExitCode":code,"OOMKilled":oom}
    def test_oom(self):
        f.validate("oom",self.state(oom=True),"",False)
        with self.assertRaises(f.a.AcceptanceDenied):
            f.validate("oom",self.state(),"",False)
    def test_pid(self):
        f.validate("pid",self.state(0),'{"denied":true,"children":31}',False)
        for output in ['{"denied":false,"children":31}','{"denied":true,"children":32}']:
            with self.assertRaises(f.a.AcceptanceDenied):
                f.validate("pid",self.state(0),output,False)
    def test_timeout(self):
        f.validate("timeout",self.state(),"ready\n",True)
        with self.assertRaises(f.a.AcceptanceDenied):
            f.validate("timeout",self.state(),"ready\n",False)
        with self.assertRaises(f.a.AcceptanceDenied):
            f.validate("timeout",self.state(),"",True)
    def test_running_not_accepted(self):
        state=self.state(oom=True)
        state["Running"]=True
        with self.assertRaises(f.a.AcceptanceDenied):
            f.validate("oom",state,"",False)
    def test_cleanup_requires_absence(self):
        with patch.object(f.a,"execute",return_value=subprocess.CompletedProcess([],0,"","")), patch.object(f,"checked",return_value="test\n"):
            with self.assertRaises(f.a.AcceptanceDenied): f.cleanup("test")
    def test_cleanup_daemon_unavailable(self):
        with patch.object(f.a,"execute",return_value=subprocess.CompletedProcess([],1,"","daemon unavailable")):
            with self.assertRaises(f.a.AcceptanceDenied): f.cleanup("test")
    def test_create_failure_cleanup_by_name(self):
        with patch.object(f.a,"check_host"),patch.object(f.a,"docker_preflight"),patch.object(f,"checked",side_effect=subprocess.TimeoutExpired("create",20)),patch.object(f,"cleanup") as cleanup:
            with self.assertRaises(subprocess.TimeoutExpired): f.run_fault("oom","sha256:"+"a"*64)
            cleanup.assert_called_once()
            self.assertTrue(cleanup.call_args.args[0].startswith("aeroforge-fault-"))
    def test_unknown_probe_rejected(self):
        with self.assertRaises(f.a.AcceptanceDenied): f.run_fault("custom","sha256:"+"a"*64)

