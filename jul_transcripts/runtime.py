"""Check the decoder without loading or downloading a model."""
from __future__ import annotations

import io
import wave


def _verify_decoder(decode_audio):
    # A tiny local PCM WAV exercises the same decoder call as the video path.
    # No external media, model, or network is involved.
    sample = io.BytesIO()
    with wave.open(sample, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * 1600)
    sample.seek(0)
    decoded = decode_audio(sample, sampling_rate=16000)
    if len(decoded) != 1600:
        raise RuntimeError("Audio decoder did not return the expected sample count.")


def check_runtime() -> str:
    """Raise early for incompatible native dependencies, including PyAV 19."""
    import av
    import faster_whisper
    from faster_whisper.audio import decode_audio
    av_version = getattr(av, "__version__", "unknown")
    fw_version = getattr(faster_whisper, "__version__", "unknown")
    try:
        _verify_decoder(decode_audio)
    except TypeError as exc:
        if "metadata_errors" in str(exc):
            raise RuntimeError(
                f"Incompatible audio decoder: PyAV {av_version}. "
                "Run Setup.cmd to install PyAV 18.1.1."
            ) from exc
        raise
    return f"Transcription engine ready (Faster-Whisper {fw_version}, PyAV {av_version}). Audio decoder check passed."
