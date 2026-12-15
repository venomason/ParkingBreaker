#!/usr/bin/env python3
"""Transcribe remaining three deep-dive m4as one at a time (PyAV bypass)."""
from __future__ import annotations

import datetime as dt
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

MEDIA = Path("/home/ghostmonday/Media/Audio/Downloads-2026-12")
OUT_DIR = Path(__file__).resolve().parent
FILES = [
    MEDIA / "Using_AI_to_Appeal_Parking_Tickets.m4a",
    MEDIA / "Engineering_an_AI_Parking_Ticket_Backend.m4a",
    MEDIA / "How_AI_Beats_Parking_Tickets.m4a",
]


def load_wav_mono_f32(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        assert wf.getnchannels() == 1 and wf.getsampwidth() == 2 and wf.getframerate() == 16000
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def ffmpeg_wav_16k(src: Path) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="pb-whisper-rem-"))
    wav = tmp / f"{src.stem}.wav"
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-y", "-i", str(src),
            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav),
        ],
        check=True,
        capture_output=True,
    )
    return wav


def transcribe_one(model: WhisperModel, audio: Path) -> Path:
    out = OUT_DIR / f"{audio.stem}.transcript.txt"
    mtime = dt.datetime.fromtimestamp(audio.stat().st_mtime, tz=dt.timezone.utc).astimezone()
    print(f"=== {audio.name} ===", flush=True)
    print("ffmpeg → wav", flush=True)
    wav = ffmpeg_wav_16k(audio)
    samples = load_wav_mono_f32(wav)
    print(f"samples {samples.shape[0]} ({samples.shape[0]/16000:.1f}s)", flush=True)
    print("transcribe ndarray…", flush=True)
    segments, info = model.transcribe(samples, beam_size=5, vad_filter=True)
    lines = [
        f"# Transcript: {audio.name}",
        f"# Source: {audio}",
        f"# Downloaded (mtime local): {mtime.isoformat()}",
        f"# Model: faster-whisper small (int8 CPU)",
        f"# Decode path: ffmpeg → wav → numpy float32 (bypass PyAV metadata_errors)",
        f"# Detected language: {info.language} (prob {info.language_probability:.3f})",
        f"# Duration: {info.duration:.2f}s",
        f"# Generated: {dt.datetime.now(dt.timezone.utc).isoformat()}",
        "",
    ]
    segs: list[str] = []
    for seg in segments:
        segs.append(seg.text.strip())
    lines.extend(segs)
    body = "\n".join(lines) + "\n"
    out.write_text(body, encoding="utf-8")
    print(f"WROTE {out} ({len(body)} chars, {len(segs)} segments)", flush=True)
    return out


def main() -> None:
    for audio in FILES:
        if not audio.is_file():
            raise SystemExit(f"missing: {audio}")
    print("Loading faster-whisper small…", flush=True)
    model = WhisperModel("small", device="cpu", compute_type="int8")
    for audio in FILES:
        transcribe_one(model, audio)
    print("DONE all three", flush=True)


if __name__ == "__main__":
    main()
