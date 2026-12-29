# Jul-Transcripts

[Download for Windows x64](https://github.com/Jul-Tools/Jul-Transcripts/releases/latest/download/Jul-Transcripts-Windows-x64.zip) · [Interactive examples and setup](https://jul-tools.github.io/Jul-Transcripts/) · [Latest release](https://github.com/Jul-Tools/Jul-Transcripts/releases/latest)

Transcribe audio and video locally on Windows x64 with faster-whisper.
Choose TXT, SRT or JSON exports from the desktop app or automate batches with the CLI.

**Windows users** — Download the Windows x64 ZIP from GitHub Releases, extract
the entire folder and open Jul-Transcripts.exe. Install Python 3.10+ with Tk
first. Setup and initial model downloads require internet. The launcher is unsigned.
See [download verification](RELEASE-TRUST.md).

**From source** — The Git checkout excludes the compiled launcher. On Windows,
run Launch.cmd. To build and run all offline tests on Linux x86-64 with GCC,
GNU ld, Python 3.12 and Tk installed, use a virtual environment and run

```bash
python -m pip install Pillow
python tools/build_windows_launcher.py
python -m unittest discover -s tests -v
bash tools/package.sh
```

Pushes and pull requests build and test the launcher. Pushing a version tag
such as `v1.3.0` publishes the tested ZIP and checksum after CI passes.
Keep recordings and transcripts out of commits and issue reports.

Copyright 2026 Jul-Transcripts contributors. Licensed under the
[Apache License 2.0](LICENSE.md). Third-party dependencies and downloaded
models retain their respective licenses.

## Version 1.3.0 — responsive cancellation, export choices and progress

- Select TXT, SRT, JSON or any combination. The desktop defaults to TXT only;
  existing Python and CLI users still default to all formats.
- The desktop runs native inference in an isolated child process. Cancel stops
  that process rather than waiting for the next segment. Completed files and
  pre-existing exports are retained; only the supervisor publishes new outputs.
- Model loading, audio decoding and waiting for the first segment display an
  animated progress bar instead of a misleading fixed 0%. Percentage progress
  resumes when segment timing is available.
- The Win32 desktop and bootstrap windows explicitly use the app's icon and
  a stable Jul-Transcripts application identity.
- The launcher remains unsigned. See [Release trust](RELEASE-TRUST.md) for
  integrity verification and the planned verified-publisher release workflow.
- Offline tests cover format selection, preservation and interruption of a
  simulated blocking worker. Actual Windows and Whisper performance testing
  is still needed.

## Version 1.2.1 — native launcher fix

Version 1.2.0's distlib entry point used an invalid shebang on some Windows
installations. The replacement is a native Win32 GUI launcher, not a distlib
stub. It discovers the local .venv first, then pythonw.exe, pyw.exe, python.exe
and py.exe using the Windows search path. It calls the existing .pyw entry
point with no console. It preserves the previous graphical dependency setup.
See launcher/native for its source. Windows runtime validation remains pending.

## Version 1.2 — one-click Windows startup and Jul-Tools branding

**Recommended:** extract the archive over your existing Jul-Transcripts folder,
close the old app, and double-click **Jul-Transcripts.exe**. The graphical
launcher needs a Python 3.10+ installation or the existing .venv; it does not bundle Python itself.
It is an unsigned Windows x64 native GUI executable with a custom app icon. If the launcher is
unavailable due to an organizational policy or missing file association,
consult your IT policy or use the included .pyw launcher if permitted.

The app checks a private .venv, creates one if needed and installs pinned
dependencies only when the runtime probe fails. The progress window contains
installation logs and Retry / Copy actions. No terminal is required for the
normal graphical launch. No administrator rights are requested. A first-time
setup requires internet access to approved Python package sources; model
downloads remain on demand. Later launches reuse the environment and model cache.

The Python engine and command-line API are unchanged. Setup.cmd and Launch.cmd
remain available as advanced diagnostic fallbacks. A startup.log file in the
app folder records startup details. The new Jul-Tools parent brand appears in
the app sidebar and the startup window. The brand-kit folder includes reusable
logo assets; the audio app retains its specific waveform icon.
Python/free distribution: an ordinary signed, self-contained installer that
bundles a private Python runtime would be a future packaging step. The current
EXE is a graphical launcher, not a standalone installer.


A local Windows-friendly desktop app and reusable Python library for turning
recordings into searchable, timestamped transcripts. The interface and application
logs are in English. Transcription preserves the original spoken language.

## Version 1.1.1 — decoder compatibility fix

Pins Faster-Whisper 1.2.1 and PyAV 18.1.1. PyAV 19 removed the decoder keyword
used by this Faster-Whisper release. Setup and application preflight now decode
a short in-memory WAV to verify compatibility without downloading a model.
Existing users: close the app, extract the update over the same folder,
run Setup.cmd again, then Launch.cmd. The model cache is not deleted.

## Version 1.1

- Original waveform/transcript icon (PNG and multi-resolution Windows ICO).
- Dark graphite workspace, high-contrast controls, Bahnschrift on Windows when available, and monospaced console.
- Settings sidebar, status counters, larger activity log with Copy and Clear actions, and a draggable queue/log splitter.
- Short English hover tooltips for controls.
- Runtime check at startup: the app imports faster-whisper before enabling Start transcription. If unavailable, run Setup.cmd and relaunch.
- GUI progress counts completed or retained transcripts; failed or cancelled recordings do not count as complete.

The source-based update can be extracted over the old Jul-Transcripts app folder
after closing the app. Do not delete the existing .venv or model cache. If you
extract to a different location, you may need to run Setup.cmd again. The CLI
and the existing Python API retain the same interface.

## Quick start (Windows)

1. Extract the ZIP into a regular folder. Do not run the app inside the ZIP.
2. If you still have the older `transcribir.py` folder, extract the new
   `Jul-Transcripts` folder inside it. Launch.cmd recognizes the old
   `.dependencias-transcripcion` and `.modelos-transcripcion` folders in the
   app directory or its parent. Keep the same Python interpreter/version used
   by the old tool.
3. Double-click `Jul-Transcripts.exe`. It checks and installs missing dependencies automatically.
   If the launcher cannot run, `Jul-Transcripts.pyw` is an alternate GUI entry point.
   `Setup.cmd` and `Launch.cmd` remain manual diagnostic fallbacks.
4. Add recordings or browse a folder, choose model and language if needed,
   select the desired export format(s), then Start transcription. The default is the original base model, two CPU
   threads, INT8 inference and voice activity detection.
5. Review the recording table and activity log. Select a recording and click
   Open output folder (or double-click a row).

Setup creates an isolated local virtual environment; no administrator access
is requested. An internet connection and access to PyPI are needed for a
fresh installation, and the first model use downloads the model if not cached.
Python 3.10+ with Tkinter is required (standard Windows Python generally includes it).
Python 3.11 or 3.12 is a conservative choice for dependency wheel compatibility.
No separate FFmpeg command-line executable is required by faster-whisper's PyAV
media decoding. Transcription runs locally on CPU; no AI API key is needed.

## Output

Each recording gets the selected formats (TXT by default in the GUI) in a folder named
`Jul-Transcripts` **beside the source recording**. Example:

```
Training videos/
  Lesson 1.mp4
  Lesson 2.mov
  Jul-Transcripts/
    Lesson 1.mp4.srt
    Lesson 1.mp4.txt
    Lesson 1.mp4.json
    Lesson 2.mov.srt
    Lesson 2.mov.txt
    Lesson 2.mov.json
```

The original extension in output names prevents collisions between recordings
with identical stems. Files from different source directories go to their
respective output folders. Folder selection searches recursively.

SRT contains numbered timed subtitles; TXT contains the transcript line by line;
JSON includes source, detected language, duration, model and segment-level text
with start/end seconds. A genuine no-speech result creates empty SRT/TXT and a
valid JSON record. Existing complete selected outputs are skipped (source metadata is verified
when JSON is selected). Partial results, invalid metadata or changed source
media detected in JSON require an explicit overwrite. Overwrite regenerates
only the selected files; unselected files are left untouched. Each file is staged before
atomic replacement; a filesystem failure during replacement could leave a
partial set, which the app reports on the next run where detectable. Original
recordings are never modified.

Progress is an estimate from the segment end time divided by audio duration,
with equal weighting per recording across the batch. Loading the model and
long pauses in speech may not advance it. The GUI counts completed, no-speech
and retained/skipped outputs plus partial progress for the current recording.
Errors or cancellations do not count as complete, so progress can step back
when an in-flight recording fails. The engine's raw Event.overall still measures
queue traversal (including final errors/cancellations) for programmatic consumers.
GUI cancellation stops the isolated inference process, even while native inference
is blocked; output publication already in progress is allowed to finish safely.
The direct reusable Python engine retains cooperative cancellation.

## Reuse as a Python package

From this directory, preferably in your project's own virtual environment:

```powershell
python -m pip install -e .
```

Example:

```python
from jul_transcripts import Transcriber, Settings

engine = Transcriber(Settings(model="base", cpu_threads=2, language=None, formats=("txt",)))
results = engine.run(
    [r"C:\Training\Lesson 1.mp4", r"C:\Training\More Lessons"],
    on_event=lambda event: print(event.kind, event.message),
)
for result in results:
    print(result.to_dict())
```

The engine imports without Tkinter or faster-whisper until actual transcription
starts. One Whisper model is lazily loaded and reused per engine instance.
For a single recording use `engine.transcribe(path)`. Pass a threading.Event
as `cancel` for cooperative cancellation. Progress callbacks execute on the
calling thread; UI applications should relay them to the UI thread.

Models: tiny, base, small, medium, large-v3, turbo. Larger models need more
RAM/CPU time. Language is None for automatic detection or a Whisper language code.
An optional Settings(cache_dir=...) allows model caching at a chosen location.

### Command-line automation

```powershell
jul-transcripts "C:\Training\Lesson 1.mp4" "C:\Training\More Lessons" --json
jul-transcripts "C:\Training" --list
jul-transcripts "C:\Training\Lesson 1.mp4" --language en --model small --formats txt srt --overwrite
```

Use `python -m jul_transcripts` as an equivalent CLI or use
`python -m jul_transcripts.interface` for the desktop UI. With `--json`, the
machine-readable result list is printed to stdout and app logs go to stderr.
Exit codes: 0 for completed/skipped/no-speech; 1 for errors or no files;
2 for invalid CLI arguments; 130 for keyboard interruption.

## Project structure

- `jul_transcripts/engine.py` — interface-agnostic transcription engine and result types
- `jul_transcripts/interface.py` — Tkinter GUI, background worker and UI-safe event queue
- `jul_transcripts/isolated.py` — cancellable child process and safe export supervisor
- `jul_transcripts/windows_icon.py` — explicit Windows icon and application identity
- `jul_transcripts/cli.py` — automation-friendly command line interface
- `pyproject.toml` — installable Python package and dependency declaration
- `Launch.cmd` / `Setup.cmd` — Windows entry points
- `tests/test_engine.py` — offline tests using a fake Whisper model
- `tests/test_interface.py` — headless progress and asset validation
- `tests/test_isolated.py` — process cancellation and output preservation tests
- `jul_transcripts/assets/` — original app icons
- `tools/create_icon.py` — reproducible icon generator (Pillow is needed only to regenerate assets; the app itself does not require Pillow)

Run offline tests from the project folder:
```
python -m unittest discover -s tests -v
```

The app is designed to run on your own computer. It has not been packaged into
a standalone EXE; Python and the model runtime remain required.

## Third-party components

Jul-Transcripts uses OpenAI Whisper models and SYSTRAN faster-whisper, both
released under the MIT license. Model weights and third-party dependency
binaries are not bundled in this source archive. Consult the original license
notices for redistribution requirements:
- Whisper: https://github.com/openai/whisper/blob/main/LICENSE
- faster-whisper: https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE
- CTranslate2: https://github.com/OpenNMT/CTranslate2/blob/master/LICENSE
