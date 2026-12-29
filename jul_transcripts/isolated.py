"""Killable inference process for the GUI; only the supervisor publishes files.

A child performs all native decoding and inference. Complete transcript payloads
are sent over a private pipe and the parent writes selected outputs. Killing the
child cannot interrupt publication or damage existing transcript files.
"""
from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import json
import os
import queue
import subprocess
import sys
import threading
import time

from .engine import Event, Result, Settings, Transcriber, output_directory, output_paths, _publish_artifacts

PREFIX = "JUL_EVENT:"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

def _send(stream, packet):
    stream.write(PREFIX + json.dumps(packet, ensure_ascii=True, separators=(",", ":")) + "\n")
    stream.flush()

def _receive(packet):
    if packet.startswith(PREFIX):
        return json.loads(packet[len(PREFIX):])
    return None

def _child_main():
    # Reserve stdout for the protocol. Native libraries generally log to stderr;
    # incidental stdout lines are ignored by the parent.
    wire = sys.stdout
    sys.stdout = sys.stderr
    request = json.loads(sys.stdin.readline())
    settings = Settings(**request["settings"])
    def event(e):
        _send(wire, {"type": "event", "event": asdict(e)})
    def publish(paths, contents, result):
        _send(wire, {"type": "publish", "contents": contents, "result": result.to_dict()})
        reply = json.loads(sys.stdin.readline())
        if not reply.get("ok"):
            raise RuntimeError(reply.get("error", "Publication not accepted."))
    Transcriber(settings, publisher=publish).run(request["paths"], on_event=event)

def _result_event(result, paths):
    index = paths.index(result.source) + 1
    return Event("result", f"{Path(result.source).name}: {result.status}. {result.message}",
                 result.source, index, len(paths), 1.0, index/len(paths), result)

def _python_console():
    exe = Path(sys.executable)
    if os.name == "nt" and exe.name.lower() == "pythonw.exe":
        candidate = exe.with_name("python.exe")
        if candidate.exists():
            return str(candidate)
    return str(exe)

def run_isolated(settings, paths, on_event, cancel, *, _command=None):
    """Manage a batch, interrupting a blocked decoder without killing the GUI."""
    paths = [str(Path(p).resolve()) for p in paths]
    if not paths:
        return []
    committed, delivered = {}, {}
    inbox = queue.Queue()
    start = time.monotonic()
    process = None
    reader = None
    failure = None
    finished = False
    try:
        command = _command or [_python_console(), "-u", "-m", "jul_transcripts.isolated"]
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                    bufsize=1, creationflags=HIDDEN)
        def read():
            try:
                for line in process.stdout:
                    try: packet = _receive(line)
                    except (ValueError, TypeError): continue
                    if packet is not None:
                        inbox.put(packet)
            finally:
                inbox.put(None)
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        process.stdin.write(json.dumps({"settings": asdict(settings), "paths": paths}, ensure_ascii=True)+"\n")
        process.stdin.flush()
        while True:
            if cancel.is_set():
                on_event(Event("log", "Stopping the isolated inference worker. Completed exports will be retained."))
                break
            try: packet = inbox.get(timeout=0.08)
            except queue.Empty:
                continue
            if packet is None:
                if not finished:
                    failure = "Inference worker stopped unexpectedly."
                break
            if packet.get("type") == "event":
                body = packet["event"]
                result = Result(**body["result"]) if body.get("result") else None
                body["result"] = result
                event = Event(**body)
                if event.kind == "finished":
                    finished = True
                    break
                if result:
                    delivered[result.source] = result
                on_event(event)
            elif packet.get("type") == "publish":
                # The child supplies only content. Derive the real destination
                # from the original, user-approved input and selected formats.
                r = Result(**packet["result"])
                try:
                    if cancel.is_set():
                        break
                    if r.source not in paths:
                        raise RuntimeError("Unexpected source in worker response.")
                    outputs = output_paths(r.source, settings.formats)
                    contents = packet["contents"]
                    if set(contents) != set(outputs):
                        raise RuntimeError("Unexpected export formats.")
                    if not settings.overwrite and any(p.exists() for p in outputs.values()):
                        raise RuntimeError("Output appeared during inference. Enable overwrite to regenerate.")
                    _publish_artifacts(outputs, contents)
                    committed[r.source] = r
                    reply = {"ok": True}
                except Exception as exc:
                    reply = {"ok": False, "error": str(exc)}
                process.stdin.write(json.dumps(reply)+"\n")
                process.stdin.flush()
    except Exception as exc:
        failure = f"{type(exc).__name__}: {exc}"
    finally:
        if process is not None:
            # Do not wait for native inference to yield. Terminate only our own
            # worker. Output publication stays in this supervisor process.
            if process.poll() is None:
                if finished and not cancel.is_set():
                    try: process.wait(timeout=1)
                    except subprocess.TimeoutExpired: pass
                if process.poll() is None:
                    process.terminate()
                    try: process.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
            if process.stdin:
                process.stdin.close()
            if reader:
                reader.join(timeout=1)
            if process.stdout:
                process.stdout.close()
    for path in paths:
        if path in delivered:
            continue
        if path in committed:
            r = committed[path]
        elif cancel.is_set():
            r = Result(path,"Cancelled",str(output_directory(path)),{},
                       elapsed_seconds=time.monotonic()-start,
                       message="Inference stopped. Existing output files were retained.")
        else:
            r = Result(path,"Error",str(output_directory(path)),{},
                       elapsed_seconds=time.monotonic()-start,
                       message=failure or "Worker ended before this recording was completed.")
        delivered[path]=r
        on_event(_result_event(r,paths))
    on_event(Event("finished","Batch cancelled." if cancel.is_set() else "Batch finished.",
                   paths[-1],len(paths),len(paths),1.0,1.0))
    return [delivered[p] for p in paths]

if __name__ == "__main__":
    _child_main()
