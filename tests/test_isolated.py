"""Exercise the real supervisor process with tiny simulated inference children."""
from pathlib import Path
import json
import sys
import tempfile
import threading
import time
import unittest

from jul_transcripts import Settings, output_paths
from jul_transcripts.isolated import run_isolated

HEADER = r'''
import json,sys,time
req=json.loads(sys.stdin.readline())
source=req["paths"][0]
def send(packet):
    print("JUL_EVENT:"+json.dumps(packet),flush=True)
def ev(kind, message, result=None):
    send({"type":"event","event":{"kind":kind,"message":message,"source":source,"index":1,"total":1,"progress":0,"overall":0,"result":result}})
'''

class IsolationTests(unittest.TestCase):
    def test_blocked_inference_stops_without_overwriting(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"audio.mp4";p.touch()
            output=output_paths(p,("txt",))["txt"]
            output.parent.mkdir();output.write_text("keep original")
            cancel=threading.Event()
            begin=time.monotonic()
            def receive(event):
                if event.kind == "started":
                    cancel.set()
            result=run_isolated(Settings(formats=("txt",),overwrite=True),[p],receive,cancel,
                                _command=[sys.executable,"-u","-c",HEADER+'\nev("started","Blocked");time.sleep(60)'])
            self.assertLess(time.monotonic()-begin,3)
            self.assertEqual(result[0].status,"Cancelled")
            self.assertEqual(output.read_text(),"keep original")
            self.assertFalse(output_paths(p,("json",))["json"].exists())

    def test_selected_output_is_published_in_parent(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/"audio.wav";source.touch()
            paths=output_paths(source)
            paths["json"].parent.mkdir()
            paths["json"].write_text("previous JSON -- untouched")
            code=HEADER+'''
result={"source":source,"status":"Completed","output_dir":"","files":{},"language":"en","segments":1,"duration_seconds":1,"elapsed_seconds":0.1,"message":"Saved"}
send({"type":"publish","contents":{"txt":"hello\\n"},"result":result})
reply=json.loads(sys.stdin.readline())
assert reply["ok"], reply
ev("result","Saved",result)
ev("finished","Done")
'''
            results=run_isolated(Settings(formats=("txt",)),[source],lambda e:None,threading.Event(),
                                 _command=[sys.executable,"-u","-c",code])
            self.assertEqual(results[0].status,"Completed")
            self.assertEqual(paths["txt"].read_text(),"hello\n")
            self.assertEqual(paths["json"].read_text(),"previous JSON -- untouched")
            self.assertFalse(paths["srt"].exists())

    def test_failed_worker_marks_unfinished_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"audio.wav";p.touch()
            result=run_isolated(Settings(),[p],lambda e:None,threading.Event(),
                                _command=[sys.executable,"-u","-c","import sys;sys.stdin.readline();sys.exit(8)"])
            self.assertEqual(result[0].status,"Error")
            self.assertFalse(output_paths(p)["txt"].exists())

if __name__=="__main__": unittest.main()
