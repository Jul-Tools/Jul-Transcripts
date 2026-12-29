"""Reusable transcription engine. No GUI or installation side effects."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable
import json
import tempfile
import threading
import time

SUPPORTED_EXTENSIONS = frozenset({
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mpeg", ".mpg",
    ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma",
})
OUTPUT_FOLDER = "Jul-Transcripts"
OUTPUT_FORMATS = ("srt", "txt", "json")


def timestamp(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    minutes, remainder = divmod(ms, 60_000)
    hours, minutes = divmod(minutes, 60)
    seconds, ms = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def discover_media(inputs: Iterable[str | Path]) -> list[Path]:
    """Expand directories recursively; reject unsupported or missing explicit files."""
    found: dict[Path, None] = {}
    for item in inputs:
        path = Path(item).expanduser().resolve()
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.is_file() and child.suffix.lower() in SUPPORTED_EXTENSIONS:
                    found[child.resolve()] = None
        elif path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            found[path] = None
        else:
            raise ValueError(f"Unsupported or missing media file: {path}")
    return list(found)


def output_directory(source: str | Path) -> Path:
    return Path(source).expanduser().resolve().parent / OUTPUT_FOLDER


def normalize_formats(formats) -> tuple[str, ...]:
    if isinstance(formats, str):
        raise ValueError("Choose one or more export formats: SRT, TXT, JSON.")
    values = tuple(formats)
    if not values or any(f not in OUTPUT_FORMATS for f in values):
        raise ValueError("Choose one or more export formats: SRT, TXT, JSON.")
    return tuple(f for f in OUTPUT_FORMATS if f in values)


def output_paths(source: str | Path, formats=OUTPUT_FORMATS) -> dict[str, Path]:
    # Retain the original extension so meeting.mp4 and meeting.mov never collide.
    path = Path(source).expanduser().resolve()
    root = output_directory(path)
    return {fmt: root / f"{path.name}.{fmt}" for fmt in normalize_formats(formats)}


@dataclass(frozen=True)
class Settings:
    model: str = "base"
    language: str | None = None
    cpu_threads: int = 2
    overwrite: bool = False
    cache_dir: str | None = None
    formats: tuple[str, ...] = OUTPUT_FORMATS

    def __post_init__(self) -> None:
        object.__setattr__(self, "formats", normalize_formats(self.formats))
        if self.model not in {"tiny", "base", "small", "medium", "large-v3", "turbo"}:
            raise ValueError("Unsupported Whisper model.")
        if not 1 <= self.cpu_threads <= 16:
            raise ValueError("CPU threads must be between 1 and 16.")
        if self.language is not None and (not self.language.isascii() or
            not self.language.isalpha() or not 2 <= len(self.language) <= 3):
            raise ValueError("Language must be a two- or three-letter code, or None.")


@dataclass(frozen=True)
class Result:
    source: str
    status: str
    output_dir: str
    files: dict[str, str]
    language: str | None = None
    segments: int = 0
    duration_seconds: float = 0.0
    elapsed_seconds: float = 0.0
    message: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Event:
    kind: str
    message: str
    source: str | None = None
    index: int = 0
    total: int = 0
    progress: float = 0.0
    overall: float = 0.0
    result: Result | None = None


class _Cancelled(Exception):
    pass


def _publish_artifacts(paths: dict[str, Path], contents: dict[str, str]) -> None:
    """Stage the selected outputs before replacing individual destination files."""
    staged: dict[str, Path] = {}
    try:
        for key, destination in paths.items():
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", suffix=".tmp",
                dir=destination.parent, delete=False,
            ) as stream:
                staged[key] = Path(stream.name)
                stream.write(contents[key])
        for key, temporary in staged.items():
            # Atomic replacement of each individual file on the same filesystem.
            temporary.replace(paths[key])
    finally:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)


class Transcriber:
    """One CPU/int8 Whisper instance, loaded lazily and reused for a batch.

    A Transcriber instance is intended for serial use; call run from one thread.
    The optional event callback runs on that same thread. UI consumers should
    relay events to their main thread.
    """
    def __init__(self, settings: Settings | None = None, *, model_factory=None, publisher=None):
        self.settings = settings or Settings()
        self._model = None
        self._model_factory = model_factory
        self._publisher = publisher

    def _load_model(self):
        if self._model is None:
            factory = self._model_factory
            if factory is None:
                try:
                    from faster_whisper import WhisperModel
                    from .runtime import check_runtime
                    check_runtime()
                except ImportError as exc:
                    raise RuntimeError(
                        "faster-whisper could not be imported. Run Setup.cmd or install "
                        "jul-transcripts in your Python environment."
                    ) from exc
                factory = WhisperModel
            options = dict(device="cpu", compute_type="int8",
                           cpu_threads=self.settings.cpu_threads)
            if self.settings.cache_dir:
                options["download_root"] = self.settings.cache_dir
            self._model = factory(self.settings.model, **options)
        return self._model

    def transcribe(self, source: str | Path, *, on_event=None,
                   cancel: threading.Event | None = None) -> Result:
        """Transcribe one media file (directory inputs belong in run)."""
        if not Path(source).expanduser().is_file():
            raise ValueError(f"Expected a media file: {source}")
        return self.run([source], on_event=on_event, cancel=cancel)[0]

    def run(self, sources: Iterable[str | Path], *,
            on_event: Callable[[Event], None] | None = None,
            cancel: threading.Event | None = None) -> list[Result]:
        files = discover_media(sources)
        total = len(files)
        results: list[Result] = []
        if not files:
            return results

        def emit(kind, message, src=None, idx=0, progress=0.0, result=None):
            overall = ((idx - 1 + progress) / total) if idx else 0.0
            if on_event:
                on_event(Event(kind, message, str(src) if src else None,
                               idx, total, progress, max(0.0, min(1.0, overall)), result))

        def check_cancel():
            if cancel is not None and cancel.is_set():
                raise _Cancelled()

        emit("log", f"Batch started: {total} recording(s).")
        for idx, source in enumerate(files, 1):
            started = time.monotonic()
            paths = output_paths(source, self.settings.formats)
            target = str(output_directory(source))
            file_labels = {key: str(path) for key, path in paths.items()}
            result = None
            try:
                check_cancel()
                existing = [path for path in paths.values() if path.exists()]
                if existing and not self.settings.overwrite:
                    if len(existing) == len(paths) and all(p.is_file() for p in existing):
                        if "json" not in paths:
                            result = Result(
                                str(source), "Skipped", target, file_labels,
                                message="Selected outputs already exist; source metadata was not verified. Enable overwrite to regenerate.",
                            )
                        else:
                            try:
                                previous = json.loads(paths["json"].read_text(encoding="utf-8"))
                                if previous.get("source") != str(source):
                                    raise ValueError("Source mismatch")
                                if previous.get("source_size_bytes") != source.stat().st_size or previous.get("source_mtime_ns") != source.stat().st_mtime_ns:
                                    raise ValueError("Recording has changed")
                                result = Result(
                                    str(source), "Skipped", target, file_labels,
                                    previous.get("language"), len(previous.get("segments", [])),
                                    float(previous.get("duration_seconds") or 0), 0,
                                    "Existing transcripts retained.",
                                )
                            except (OSError, ValueError, TypeError, AttributeError):
                                raise RuntimeError("Existing outputs do not match this recording. Enable overwrite to regenerate them.")
                    else:
                        raise RuntimeError("Partial output already exists. Enable overwrite to regenerate the output set.")
                else:
                    if self._model is None:
                        emit("loading", f"Loading {self.settings.model} model; the first run may download model files.", source, idx)
                    model = self._load_model()
                    check_cancel()
                    emit("decoding", f"Decoding audio from {source.name}", source, idx)
                    source_stat = source.stat()
                    segments, info = model.transcribe(
                        str(source), language=self.settings.language,
                        beam_size=1, vad_filter=True,
                    )
                    duration = float(getattr(info, "duration", 0) or 0)
                    language = getattr(info, "language", None)
                    probability = getattr(info, "language_probability", None)
                    emit("started", f"Inference started; waiting for the first speech segment ({language or 'unknown'}, {duration:.0f}s audio).", source, idx)
                    records, subtitles, lines = [], [], []
                    fraction = 0.0
                    last_update = 0.0
                    for segment in segments:
                        check_cancel()
                        line = segment.text.strip()
                        if line:
                            n = len(records) + 1
                            start, end = float(segment.start), float(segment.end)
                            records.append({"id": n, "start_seconds": start,
                                            "end_seconds": end, "text": line})
                            subtitles.append(f"{n}\n{timestamp(start)} --> {timestamp(end)}\n{line}\n")
                            lines.append(line)
                        # Audio timeline estimate; it may pause when there is silence.
                        if duration > 0:
                            fraction = max(fraction, min(0.99, float(segment.end) / duration))
                        now = time.monotonic()
                        if now - last_update >= 0.2:
                            emit("progress", f"{len(records)} segment(s) processed", source, idx, fraction)
                            last_update = now
                    check_cancel()
                    latest = source.stat()
                    if latest.st_mtime_ns != source_stat.st_mtime_ns or latest.st_size != source_stat.st_size:
                        raise RuntimeError("The recording changed during transcription. Try again after it is fully saved.")
                    metadata = {
                        "schema_version": 1, "source": str(source),
                        "source_size_bytes": source_stat.st_size,
                        "source_mtime_ns": source_stat.st_mtime_ns,
                        "language": language, "language_probability": probability,
                        "duration_seconds": duration, "model": self.settings.model,
                        "segments": records,
                    }
                    contents = {
                        "srt": "\n".join(subtitles) + ("\n" if subtitles else ""),
                        "txt": "\n".join(lines) + ("\n" if lines else ""),
                        "json": json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                    }
                    emit("saving", f"Writing {', '.join(f.upper() for f in paths)} for {source.name}", source, idx, fraction)
                    check_cancel()
                    pending_result = Result(
                        str(source), "Completed" if records else "No speech", target,
                        file_labels, language, len(records), duration,
                        time.monotonic() - started,
                        "Transcription saved." if records else "No speech detected; empty transcripts saved.",
                    )
                    selected_contents = {fmt: contents[fmt] for fmt in paths}
                    if self._publisher is None:
                        _publish_artifacts(paths, selected_contents)
                    else:
                        self._publisher(paths, selected_contents, pending_result)
                    result = pending_result
            except _Cancelled:
                result = Result(str(source), "Cancelled", target, {},
                                elapsed_seconds=time.monotonic() - started,
                                message="Cancelled before output was published.")
            except Exception as exc:
                result = Result(str(source), "Error", target, {},
                                elapsed_seconds=time.monotonic() - started,
                                message=f"{type(exc).__name__}: {exc}")
            results.append(result)
            emit("result", f"{source.name}: {result.status}. {result.message}", source, idx, 1.0, result)
        emit("finished", "Batch finished.", files[-1], total, 1.0)
        return results
