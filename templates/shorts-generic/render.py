#!/usr/bin/env python3
"""Generic 9:16 shorts template for all of Ali's channels.

Spec: {id, channel_ar, hook, hook_narration?, slides:[{heading, body,
narration}], outro, outro_narration?, voice, rtl}
Audio modes:
  - TTS per slide (default): voice e.g. ar-EG-SalmaNeural (دليل التمريض/
    فيسبوك), en-US-AriaNeural calm (overwhelming; add rate in narration).
  - Whole-video audio: spec.audio_url or spec.audio_file (e.g. Quran
    recitation by Muhammad Ayyoub — no hook framing inside recitation;
    hook field is then just the surah title shown from second one).
    Slide durations split the audio evenly.
Usage mirrors sanad-question/render.py (--batch/--id/--spec/--out).
"""
import argparse
import asyncio
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sanad-question"))
import render as base  # noqa: E402  (shared slide/ffmpeg helpers)

SS, SW, SH = base.SS, base.SW, base.SH


def is_ar(text):
    return any("\u0600" <= c <= "\u06ff" for c in text or "")


def draw_visual(d, shape, frac):
    """Breathing visual below the text: a circle/square that grows and
    shrinks with the breath, or a bar that fills (inhale) / empties
    (exhale). frac 0..1. Drawn low on the slide so it never collides
    with the heading/body text."""
    cx, cy = SW / 2, int(1520 * SS)
    teal = (45, 212, 191)
    if shape == "circle":
        r = int((90 + 150 * max(0.0, min(1.0, frac))) * SS)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=teal, width=int(10 * SS))
        d.ellipse([cx - int(14 * SS), cy - int(14 * SS),
                   cx + int(14 * SS), cy + int(14 * SS)], fill=teal)
    elif shape == "square":
        r = int((110 + 90 * max(0.0, min(1.0, frac))) * SS)
        d.rectangle([cx - r, cy - r, cx + r, cy + r], outline=teal, width=int(10 * SS))
        d.ellipse([cx - int(14 * SS), cy - int(14 * SS),
                   cx + int(14 * SS), cy + int(14 * SS)], fill=(245, 197, 66))
    elif shape == "bar":
        w, h = int(700 * SS), int(46 * SS)
        x0, y0 = cx - w / 2, cy - h / 2
        d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=h / 2,
                            outline=teal, width=int(5 * SS))
        f = max(0.0, min(1.0, frac))
        if f > 0.02:
            d.rounded_rectangle([x0, y0, x0 + int(w * f), y0 + h], radius=h / 2, fill=teal)


def text_slide(channel, heading, body, rtl, big=False, shape=None, frac=0.5):
    img, d = base.base_slide()
    if channel:
        base.chip(d, channel, SW / 2, int(150 * SS), rtl=rtl)
    y = int(560 * SS) if big else int(480 * SS)
    if heading:
        # Arabic hook font (NotoKufiArabic) has no Latin glyphs: English
        # headings rendered as tofu boxes. Use a Latin bold font for LTR.
        if rtl:
            fnt = base.F_HOOK(96) if big else base.F_HOOK(72)
        else:
            fnt = base.F_EN_B(96) if big else base.F_EN_B(72)
        lines = base.wrap(d, heading, fnt, SW - int(160 * SS), rtl=rtl)
        y = base.draw_lines(d, lines, fnt, SW / 2, y, base.WHITE,
                            int(140 * SS) if big else int(104 * SS), rtl=rtl)
        y += int(50 * SS)
    if body:
        fnt = base.F_AR(54) if rtl else base.F_EN(50)
        lines = base.wrap(d, body, fnt, SW - int(190 * SS), rtl=rtl)
        base.draw_lines(d, lines, fnt, SW / 2, y, (215, 240, 242),
                        int(86 * SS), rtl=rtl)
    if shape:
        draw_visual(d, shape, frac)
    return img


def build_slides(spec):
    rtl = spec.get("rtl", is_ar(spec.get("hook", "")))
    silent = bool(spec.get("silent"))
    hook_min = 4.0 if silent else 3.0
    slide_min = 5.0 if silent else 4.0
    outro_min = 4.0 if silent else 3.5
    hook_shape = spec.get("shape")
    slides = [(text_slide(spec.get("channel_ar", ""), spec["hook"],
                           spec.get("hook_body", ""), rtl, big=True,
                           shape=hook_shape, frac=spec.get("frac", 0.5)),
               spec.get("hook_narration", spec["hook"]), hook_min)]
    for s in spec.get("slides", [])[:5]:
        slides.append((text_slide(spec.get("channel_ar", ""), s.get("heading", ""),
                                  s.get("body", ""), rtl,
                                  shape=s.get("shape", hook_shape),
                                  frac=s.get("frac", 0.5)),
                       s.get("narration", s.get("body") or s.get("heading", "")), slide_min))
    if spec.get("outro"):
        slides.append((text_slide(spec.get("channel_ar", ""), spec["outro"], "", rtl, big=True,
                                   shape=hook_shape, frac=spec.get("frac", 0.5)),
                       spec.get("outro_narration", spec["outro"]), outro_min))
    if spec.get("loop"):
        # Seamless loop: end on the opening slide so a Short replaying
        # returns to its start instead of cutting to black.
        slides.append((text_slide(spec.get("channel_ar", ""), spec["hook"], "", rtl, big=True,
                                   shape=hook_shape, frac=spec.get("frac", 0.5)),
                       spec.get("loop_narration", spec["hook"]), 2.0))
    return slides


def breath_audio(dur, out_path):
    """Soft breath-like swell (procedural: filtered pink noise with a
    slow ~5s amplitude cycle). No voice. Used for silent technique Shorts."""
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
           "-i", f"anoisesrc=color=pink:duration={dur:.2f}:amplitude=0.5",
           "-af", "lowpass=f=400,tremolo=f=0.2:d=0.8,volume=0.35",
           "-c:a", "libmp3lame", "-ar", "48000", str(out_path)]
    base.run(cmd)


def render(spec, out_path):
    voice = spec.get("voice", "ar-EG-SalmaNeural")
    slides = build_slides(spec)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        whole_audio = None
        if spec.get("audio_url") or spec.get("audio_file"):
            whole_audio = tmp / "whole.mp3"
            if spec.get("audio_url"):
                urllib.request.urlretrieve(spec["audio_url"], whole_audio)
            else:
                whole_audio.write_bytes(Path(spec["audio_file"]).read_bytes())
            total = base.probe_duration(whole_audio)
            per = total / len(slides)
        segments = []
        for i, (img, narration, min_dur) in enumerate(slides):
            png = tmp / f"slide{i}.png"
            img.save(png)
            if whole_audio:
                dur = per
                audio = whole_audio
                offset = per * i
            elif spec.get("silent"):
                audio = tmp / f"breath{i}.mp3"
                breath_audio(min_dur + 1.0, audio)
                dur = min_dur + 1.0
                offset = 0
            else:
                audio = tmp / f"voice{i}.mp3"
                asyncio.run(base.tts(narration, voice, audio))
                dur = max(min_dur, base.probe_duration(audio) + 0.7)
                offset = 0
            frames = int(dur * 30)
            seg = tmp / f"seg{i}.mp4"
            vf = (f"scale={SW}:{SH},zoompan=z='min(1+0.0006*on,1.07)'"
                  f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                  f":d={frames}:s={base.W}x{base.H}:fps=30,format=yuv420p")
            cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", png]
            if whole_audio:
                cmd += ["-ss", f"{offset:.2f}"]
            cmd += ["-i", audio, "-vf", vf, "-t", f"{dur:.2f}",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                    "-af", "apad", "-shortest", seg]
            base.run(cmd)
            segments.append(seg)
        concat = tmp / "concat.txt"
        concat.write_text("".join(f"file '{s}'\n" for s in segments))
        base.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                  "-i", concat, "-c", "copy", "-movflags", "+faststart", out_path])
    print(f"OK {out_path} duration={base.probe_duration(out_path):.1f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch")
    ap.add_argument("--id")
    ap.add_argument("--spec")
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice", help="override spec voice")
    args = ap.parse_args()
    if args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    else:
        batch = json.loads(Path(args.batch).read_text(encoding="utf-8"))
        spec = next(s for s in batch if s["id"] == args.id)
    if args.voice:
        spec["voice"] = args.voice
    render(spec, args.out)


if __name__ == "__main__":
    main()
