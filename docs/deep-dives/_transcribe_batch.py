#!/usr/bin/env python3
"""One-off batch: faster-whisper small for Dec 14 Downloads deep dives."""
from __future__ import annotations

import datetime as dt
import subprocess
import tempfile
from pathlib import Path

from faster_whisper import WhisperModel

FILES = [
    Path("/home/ghostmonday/Downloads/How_AI_Beats_City_Parking_Tickets.m4a"),
    Path("/home/ghostmonday/Downloads/Using_AI_to_Appeal_Parking_Tickets.m4a"),
    Path("/home/ghostmonday/Downloads/Engineering_an_AI_Parking_Ticket_Backend.m4a"),
    Path("/home/ghostmonday/Downloads/How_AI_Beats_Parking_Tickets.m4a"),
]
OUT_DIR = Path(__file__).resolve().parent


def to_wav_16k(audio: Path) -> Path:
    """Decode via ffmpeg to avoid PyAV decode issues on some m4a builds."""
    tmp = Path(tempfile.mkdtemp(prefix="pb-whisper-"))
    wav = tmp / f"{audio.stem}.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-i",
            str(audio),
            "-ar",
            "16000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(wav),
        ],
        check=True,
        capture_output=True,
    )
    return wav


def transcribe_one(model: WhisperModel, audio: Path) -> Path:
    stem = audio.stem
    out = OUT_DIR / f"{stem}.transcript.txt"
    wav = to_wav_16k(audio)
    segments, info = model.transcribe(str(wav), beam_size=5, vad_filter=True)
    mtime = dt.datetime.fromtimestamp(audio.stat().st_mtime, tz=dt.timezone.utc).astimezone()
    lines = [
        f"# Transcript: {audio.name}",
        f"# Source: {audio}",
        f"# Downloaded (mtime local): {mtime.isoformat()}",
        f"# Model: faster-whisper small (int8 CPU)",
        f"# Detected language: {info.language} (prob {info.language_probability:.3f})",
        f"# Duration: {info.duration:.2f}s",
        f"# Generated: {dt.datetime.now(dt.timezone.utc).isoformat()}",
        "",
    ]
    for seg in segments:
        lines.append(seg.text.strip())
    body = "\n".join(lines) + "\n"
    out.write_text(body, encoding="utf-8")
    print(f"WROTE {out} ({len(body)} chars)")
    return out


def main() -> None:
    print("Loading faster-whisper small...")
    model = WhisperModel("small", device="cpu", compute_type="int8")
    for audio in FILES:
        if not audio.is_file():
            raise SystemExit(f"missing: {audio}")
        print(f"Transcribing {audio.name}...")
        transcribe_one(model, audio)
    print("DONE")


if __name__ == "__main__":
    main()