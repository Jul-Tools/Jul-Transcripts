"""Headless tests for initialization logic and the Windows GUI launcher format."""
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock
import bootstrap


class StartupTests(TestCase):
    def test_missing_environment_does_not_run_probe(self):
        with TemporaryDirectory() as root, mock.patch.object(bootstrap.subprocess,"run") as run:
            ok, msg=bootstrap.run_check(Path(root)/"missing.exe",{})
        self.assertFalse(ok)
        run.assert_not_called()

    def test_existing_runtime_check_no_install(self):
        with TemporaryDirectory() as root:
            path=Path(root)/"python.exe";path.touch()
            fake=SimpleNamespace(returncode=0,stdout="Decoder check passed")
            with mock.patch.object(bootstrap.subprocess,"run",return_value=fake) as run:
                ok,msg=bootstrap.run_check(path,{})
            self.assertTrue(ok)
            self.assertIn("Decoder check passed",msg)
            self.assertIn("18.1.1",run.call_args.args[0][-1])

    def test_reuse_healthy_env_without_pip(self):
        obj=mock.Mock(); obj.env={}
        with mock.patch.object(bootstrap,"venv_python",return_value=Path("fake")),mock.patch.object(bootstrap,"run_check",return_value=(True,"Ready")):
            bootstrap.Bootstrap.prepare(obj)
        obj.command.assert_not_called()
        obj.emit.assert_any_call("ready","fake")

    def test_fresh_install_creates_env_then_installs(self):
        obj=mock.Mock();obj.env={}
        with TemporaryDirectory() as root:
            path=Path(root)/"python.exe"
            with mock.patch.object(bootstrap,"venv_python",return_value=path),mock.patch.object(bootstrap,"run_check",side_effect=[(False,"Missing"),(True,"Ready")]):
                bootstrap.Bootstrap.prepare(obj)
            self.assertEqual(obj.command.call_count,2)
            self.assertIn("venv",obj.command.call_args_list[0].args[0])
            self.assertIn("install",obj.command.call_args_list[1].args[0])
            obj.emit.assert_any_call("ready",str(path))

    def test_unsafe_pythonpath_is_removed(self):
        with mock.patch.dict(bootstrap.os.environ,{"PYTHONPATH":"arbitrary","HF_HOME":"existing-cache"}):
            env=bootstrap.environment()
        self.assertNotIn("PYTHONPATH",env)
        self.assertEqual(env["HF_HOME"],"existing-cache")

    def test_gui_launcher_is_native_pe(self):
        exe=bootstrap.ROOT/"Jul-Transcripts.exe"
        b=exe.read_bytes()
        self.assertEqual(b[:2],b"MZ")
        pe=struct.unpack_from("<I",b,0x3c)[0]
        self.assertEqual(b[pe:pe+4],b"PE\0\0")
        self.assertEqual(struct.unpack_from("<H",b,pe+4)[0],0x8664)
        self.assertEqual(struct.unpack_from("<H",b,pe+24+68)[0],2)
        self.assertIn(b"CreateProcessW\0",b)
        self.assertIn(b"SearchPathW\0",b)
        self.assertIn("Jul-Transcripts.pyw".encode("utf-16-le"),b)
        self.assertIn(".venv\\Scripts\\pythonw.exe".encode("utf-16-le"),b)
        self.assertIn("pyw.exe".encode("utf-16-le"),b)
        self.assertNotIn(b"/usr/bin/env",b)
        opt=pe+24
        for idx in (1,2,5,12):
            va,size=struct.unpack_from("<II",b,opt+112+idx*8)
            self.assertGreater(va,0)
            self.assertGreater(size,0)

if __name__=="__main__":
    import unittest;unittest.main()
