#!/usr/bin/env python3
"""Transcribe How_AI_Beats_City_Parking_Tickets with faster-whisper small.

PyAV 19.x removed av.open(..., metadata_errors=...), which faster-whisper
1.2.1 still passes. Bypass: ffmpeg → WAV → numpy float32 → transcribe(ndarray).
"""
from __future__ import annotations

import datetime as dt
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

CANDIDATES = [
    Path("/home/ghostmonday/Downloads/How_AI_Beats_City_Parking_Tickets.m4a"),
    Path("/home/ghostmonday/Media/Audio/Downloads-2026-12/How_AI_Beats_City_Parking_Tickets.m4a"),
]
EXISTING_WAV = Path("/tmp/pb-whisper-one-dxf3g94z/How_AI_Beats_City_Parking_Tickets.wav")
OUT = Path(__file__).resolve().parent / "How_AI_Beats_City_Parking_Tickets.transcript.txt"


def resolve_audio() -> Path:
    for p in CANDIDATES:
        if p.is_file():
            return p
    raise SystemExit(f"missing audio; tried: {CANDIDATES}")


def load_wav_mono_f32(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 16000
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def ffmpeg_wav_16k(src: Path) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="pb-whisper-one-"))
    wav = tmp / f"{src.stem}.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-i",
            str(src),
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


def main() -> None:
    audio = resolve_audio()
    mtime = dt.datetime.fromtimestamp(audio.stat().st_mtime, tz=dt.timezone.utc).astimezone()
    print(f"source: {audio}")
    if EXISTING_WAV.is_file():
        wav = EXISTING_WAV
        print(f"reusing wav: {wav}")
    else:
        print("ffmpeg → wav")
        wav = ffmpeg_wav_16k(audio)
    samples = load_wav_mono_f32(wav)
    print(f"samples: {samples.shape[0]} ({samples.shape[0]/16000:.1f}s)")
    print("Loading faster-whisper small (cpu int8)...")
    model = WhisperModel("small", device="cpu", compute_type="int8")
    print("Transcribing (ndarray — skips PyAV decode_audio)...")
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
    # Consume generator fully before writing.
    body_segs: list[str] = []
    for seg in segments:
        body_segs.append(seg.text.strip())
    lines.extend(body_segs)
    body = "\n".join(lines) + "\n"
    OUT.write_text(body, encoding="utf-8")
    print(f"WROTE {OUT} ({len(body)} chars, {len(body_segs)} segments)")


if __name__ == "__main__":
    main()
