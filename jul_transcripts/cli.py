"""Command-line interface suitable for automation and AI tools."""
import argparse
import json
import sys
from .engine import Settings, Transcriber, discover_media


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="jul-transcripts", description="Transcribe local media into SRT, TXT and JSON.")
    parser.add_argument("inputs", nargs="+", help="Media files or folders (folders are searched recursively).")
    parser.add_argument("--model", choices=("tiny", "base", "small", "medium", "large-v3", "turbo"), default="base")
    parser.add_argument("--language", default="auto", help="Language code, or auto for detection.")
    parser.add_argument("--threads", type=int, default=2, help="CPU threads (1-16).")
    parser.add_argument("--cache-dir", help="Optional local Whisper model cache directory.")
    parser.add_argument("--formats", nargs="+", choices=("srt", "txt", "json"), default=("srt", "txt", "json"), help="Choose output formats.")
    parser.add_argument("--overwrite", action="store_true", help="Regenerate existing transcripts.")
    parser.add_argument("--list", action="store_true", help="List discovered files without transcribing.")
    parser.add_argument("--json", action="store_true", help="Write machine-readable results to stdout; logs go to stderr.")
    args = parser.parse_args(argv)
    try:
        files = discover_media(args.inputs)
        settings = Settings(args.model, None if args.language.lower() == "auto" else args.language.lower(),
                            args.threads, args.overwrite, args.cache_dir, tuple(args.formats))
    except ValueError as exc:
        parser.error(str(exc))
    if not files:
        print("No supported recordings found.", file=sys.stderr)
        return 1
    if args.list:
        print(json.dumps([str(path) for path in files], ensure_ascii=False, indent=2) if args.json else "\n".join(map(str, files)))
        return 0
    def log(event):
        if event.kind != "progress":
            print(event.message, file=sys.stderr, flush=True)
    try:
        results = Transcriber(settings).run(files, on_event=log)
    except KeyboardInterrupt:
        print("Interrupted by user.", file=sys.stderr)
        return 130
    if args.json:
        print(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2))
    else:
        for status in ("Completed", "No speech", "Skipped", "Error", "Cancelled"):
            print(f"{status}: {sum(r.status == status for r in results)}")
    return 1 if any(r.status in ("Error", "Cancelled") for r in results) else 0
