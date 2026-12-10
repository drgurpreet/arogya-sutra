#!/usr/bin/env python3
"""Build a dialogue-style podcast .m4a from a JSON script using macOS `say` + `afconvert`.

Each script line is synthesized separately (so English can alternate between two
voices), normalised to mono/16-bit/22050 Hz, then concatenated with a short
silence gap and encoded to AAC (.m4a).

Usage:
    python3 scripts/make_podcast.py path/to/script.json path/to/output.m4a
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import wave

SAMPLE_RATE = 22050
GAP_SECONDS = 0.45


def say_to_wav(text: str, voice: str, rate: int, out_wav: str, tmp_dir: str, index: int, pitch: int = 0) -> None:
    aiff = os.path.join(tmp_dir, f"line_{index:03d}.aiff")
    txt_path = os.path.join(tmp_dir, f"line_{index:03d}.txt")
    # Embedded `say` command: shifts pitch base so two roles sharing one voice
    # (e.g. only "Lekha" exists for Hindi) still sound distinguishable.
    spoken_text = f"[[pbas {pitch:+d}]]{text}" if pitch else text
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(spoken_text)
    subprocess.run(["say", "-v", voice, "-r", str(rate), "-f", txt_path, "-o", aiff], check=True)
    subprocess.run(
        ["afconvert", aiff, out_wav, "-d", f"LEI16@{SAMPLE_RATE}", "-f", "WAVE", "-c", "1"],
        check=True,
    )


def make_silence_wav(path: str, duration_s: float) -> None:
    nframes = int(duration_s * SAMPLE_RATE)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(b"\x00\x00" * nframes)


def concat_wavs(wav_paths, out_path: str) -> None:
    with wave.open(out_path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        for p in wav_paths:
            with wave.open(p, "rb") as w:
                out.writeframes(w.readframes(w.getnframes()))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("script_json", help="JSON list of {speaker, voice, rate, text}")
    ap.add_argument("out_m4a", help="Output .m4a path")
    args = ap.parse_args()

    with open(args.script_json, encoding="utf-8") as f:
        lines = json.load(f)

    with tempfile.TemporaryDirectory() as tmp:
        silence_path = os.path.join(tmp, "silence.wav")
        make_silence_wav(silence_path, GAP_SECONDS)

        wav_sequence = []
        for i, line in enumerate(lines):
            wav_path = os.path.join(tmp, f"line_{i:03d}.wav")
            say_to_wav(line["text"], line["voice"], line.get("rate", 180), wav_path, tmp, i, line.get("pitch", 0))
            wav_sequence.append(wav_path)
            wav_sequence.append(silence_path)

        combined_wav = os.path.join(tmp, "combined.wav")
        concat_wavs(wav_sequence, combined_wav)

        out_dir = os.path.dirname(os.path.abspath(args.out_m4a))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        subprocess.run(
            ["afconvert", combined_wav, args.out_m4a, "-f", "m4af", "-d", "aac"],
            check=True,
        )
    print(f"Wrote {args.out_m4a}")


if __name__ == "__main__":
    main()
