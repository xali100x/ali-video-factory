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


def story_slide(channel, heading, body, scene, stage=0.0, big=False, rtl=False):
    """Warm storybook slide: plum-to-amber gradient, flat illustrated
    scene (button/jar/mirror/train) in the lower half, big text above.
    stage 0..1 progresses the scene (clock hands, coin fill, grey hair,
    train position) so a sequence of slides tells the story."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (SW, SH), (38, 24, 54))
    d = ImageDraw.Draw(img, "RGBA")
    top, bot = (38, 24, 54), (110, 52, 34)
    for y in range(SH):
        t = y / SH
        d.line([(0, y), (SW, y)], fill=tuple(int(top[i] + (bot[i]-top[i])*t) for i in range(3)))
    # stars + moon
    import random
    rng = random.Random(7)
    for _ in range(70):
        x, y = rng.randrange(SW), rng.randrange(int(900*SS))
        r = rng.choice([2, 3, 4]) * SS
        d.ellipse([x-r, y-r, x+r, y+r], fill=(255, 240, 200, 160))
    mx, my, mr = int(945*SS), int(235*SS), int(68*SS)
    d.ellipse([mx-mr, my-mr, mx+mr, my+mr], fill=(250, 220, 150))
    d.ellipse([mx-mr+int(55*SS), my-mr-int(20*SS), mx+mr+int(55*SS), my+mr-int(20*SS)], fill=(52, 32, 58))
    # hills / ground
    d.ellipse([-int(400*SS), int(1580*SS), int(700*SS), int(2050*SS)], fill=(44, 30, 52))
    d.ellipse([int(420*SS), int(1650*SS), int(1500*SS), int(2100*SS)], fill=(58, 36, 48))
    cx = SW // 2
    gold, cream, red = (245, 197, 66), (255, 243, 214), (214, 69, 65)
    if scene == "button":
        # pedestal + glowing button + clock whose hands turn with stage
        d.rectangle([cx-int(200*SS), int(1500*SS), cx+int(200*SS), int(1720*SS)], fill=(70, 46, 66))
        d.rectangle([cx-int(260*SS), int(1460*SS), cx+int(260*SS), int(1520*SS)], fill=(92, 60, 84))
        br = int(150*SS)
        d.ellipse([cx-br, int(1395*SS)-br//2, cx+br, int(1395*SS)+br//2], fill=red, outline=gold, width=int(8*SS))
        d.ellipse([cx-br//2, int(1360*SS), cx+br//3, int(1405*SS)], fill=(240, 120, 110))
        import math
        kx, ky, kr = cx, int(980*SS), int(150*SS)
        d.ellipse([kx-kr, ky-kr, kx+kr, ky+kr], fill=cream, outline=gold, width=int(10*SS))
        for a in range(12):
            ang = a * math.pi / 6
            d.ellipse([kx+int((kr-28*SS)*math.sin(ang))-4*SS, ky-int((kr-28*SS)*math.cos(ang))-4*SS,
                       kx+int((kr-28*SS)*math.sin(ang))+4*SS, ky-int((kr-28*SS)*math.cos(ang))+4*SS], fill=(90, 60, 40))
        ang = stage * 4 * math.pi
        d.line([kx, ky, kx+int(95*SS*math.sin(ang)), ky-int(95*SS*math.cos(ang))], fill=(60, 40, 60), width=int(12*SS))
        d.line([kx, ky, kx+int(65*SS*math.sin(ang/12)), ky-int(65*SS*math.cos(ang/12))], fill=(60, 40, 60), width=int(16*SS))
    elif scene == "jar":
        jx0, jx1, jy0, jy1 = cx-int(240*SS), cx+int(240*SS), int(1050*SS), int(1750*SS)
        fill_h = int((jy1-jy0-60*SS) * max(0.05, min(1.0, stage)))
        d.rounded_rectangle([jx0+int(18*SS), jy1-fill_h, jx1-int(18*SS), jy1-int(18*SS)], radius=int(50*SS), fill=(232, 164, 60))
        import random as _r
        rng2 = _r.Random(11)
        for _ in range(int(60*stage)+4):
            x = rng2.randrange(jx0+int(50*SS), jx1-int(50*SS))
            y = rng2.randrange(jy1-fill_h+int(20*SS), jy1-int(50*SS)) if fill_h > 90*SS else jy1-int(60*SS)
            r = int(26*SS)
            d.ellipse([x-r, y-r, x+r, y+r], fill=gold, outline=(180, 120, 30), width=int(4*SS))
        d.rounded_rectangle([jx0, jy0, jx1, jy1], radius=int(70*SS), outline=cream, width=int(10*SS))
        d.rectangle([jx0-int(30*SS), jy0-int(60*SS), jx1+int(30*SS), jy0], fill=(120, 80, 90))
        if stage > 0.8:  # crack
            pts = [(cx-int(60*SS), jy0+int(80*SS)), (cx+int(30*SS), jy0+int(260*SS)),
                   (cx-int(80*SS), jy0+int(430*SS)), (cx+int(50*SS), jy0+int(620*SS))]
            d.line(pts, fill=(255, 255, 255), width=int(7*SS))
    elif scene == "mirror":
        mx2, my2 = cx, int(1350*SS)
        d.ellipse([mx2-int(300*SS), my2-int(430*SS), mx2+int(300*SS), my2+int(430*SS)], fill=gold)
        d.ellipse([mx2-int(255*SS), my2-int(385*SS), mx2+int(255*SS), my2+int(385*SS)], fill=(196, 222, 235))
        # reflected head + shoulders; grey hair grows with stage
        d.ellipse([mx2-int(110*SS), my2-int(190*SS), mx2+int(110*SS), my2+int(30*SS)], fill=(238, 195, 160))
        hair = (90, 70, 60) if stage < 0.5 else (200, 200, 205)
        d.pieslice([mx2-int(115*SS), my2-int(215*SS), mx2+int(115*SS), my2-int(35*SS)], 180, 360, fill=hair)
        d.pieslice([mx2-int(210*SS), my2+int(40*SS), mx2+int(210*SS), my2+int(420*SS)], 180, 360, fill=(70, 90, 130))
        d.rectangle([mx2-int(40*SS), my2+int(430*SS), mx2+int(40*SS), my2+int(560*SS)], fill=gold)
    elif scene == "train":
        # tracks + train sliding in with stage, station clock
        ty = int(1450*SS)
        d.line([0, ty+int(300*SS), SW, ty+int(300*SS)], fill=(30, 22, 36), width=int(14*SS))
        for i in range(9):
            x = int(i*140*SS)
            d.line([x, ty+int(270*SS), x-int(60*SS), ty+int(340*SS)], fill=(90, 60, 50), width=int(12*SS))
        tx = int(-500*SS + stage * 900*SS)
        d.rounded_rectangle([tx, ty-int(260*SS), tx+int(760*SS), ty+int(220*SS)], radius=int(60*SS), fill=(46, 110, 120))
        d.rectangle([tx, ty+int(60*SS), tx+int(760*SS), ty+int(120*SS)], fill=gold)
        for i in range(4):
            wx = tx + int((60+i*175)*SS)
            d.rounded_rectangle([wx, ty-int(190*SS), wx+int(120*SS), ty-int(40*SS)], radius=int(24*SS), fill=(255, 230, 170))
        for wx in (tx+int(130*SS), tx+int(600*SS)):
            d.ellipse([wx-int(70*SS), ty+int(180*SS), wx+int(70*SS), ty+int(320*SS)], fill=(35, 28, 40), outline=cream, width=int(6*SS))
        import math
        kx, ky, kr = int(870*SS), int(980*SS), int(110*SS)
        d.ellipse([kx-kr, ky-kr, kx+kr, ky+kr], fill=cream, outline=gold, width=int(8*SS))
        ang = (0.9 + stage*0.2) * 2 * math.pi
        d.line([kx, ky, kx+int(70*SS*math.sin(ang)), ky-int(70*SS*math.cos(ang))], fill=(60, 40, 60), width=int(10*SS))
    elif scene == "rain":
        # cloud + rain streaks; puddle grows and sun peeks out with stage
        import random as _r
        for (ox, oy, r) in [(-260, 0, 190), (0, -70, 240), (260, 0, 190)]:
            d.ellipse([cx+int((ox-r)*SS), int((1080+oy-r//2)*SS),
                       cx+int((ox+r)*SS), int((1080+oy+r//2)*SS)], fill=(92, 84, 120))
        rng3 = _r.Random(5)
        for _ in range(int(30 + 70*stage)):
            x = rng3.randrange(int(120*SS), SW-int(120*SS))
            y0 = rng3.randrange(int(1180*SS), int(1620*SS))
            d.line([x, y0, x-int(26*SS), y0+int(90*SS)], fill=(150, 200, 235), width=int(7*SS))
        pw = int((220 + 420*stage)*SS)
        d.ellipse([cx-pw, int(1700*SS), cx+pw, int(1830*SS)], fill=(90, 140, 190))
        if stage > 0.55:
            sx, sy, sr = int(880*SS), int(920*SS), int(95*SS)
            d.ellipse([sx-sr, sy-sr, sx+sr, sy+sr], fill=(250, 214, 120))
    elif scene == "market":
        # stall awning + counter + big price tag that grows with stage
        for i in range(6):
            x0 = cx + int((-480+i*160)*SS)
            col = red if i % 2 == 0 else cream
            d.polygon([(x0, int(1150*SS)), (x0+int(160*SS), int(1150*SS)),
                       (x0+int(190*SS), int(1030*SS)), (x0-int(30*SS), int(1030*SS))], fill=col)
        d.rectangle([cx-int(430*SS), int(1500*SS), cx+int(430*SS), int(1760*SS)], fill=(96, 62, 48))
        d.rectangle([cx-int(470*SS), int(1450*SS), cx+int(470*SS), int(1520*SS)], fill=(126, 84, 60))
        tr = int((150 + 110*stage)*SS)
        tx, ty = cx, int(1290*SS)
        d.ellipse([tx-tr, ty-tr, tx+tr, ty+tr], fill=gold, outline=cream, width=int(9*SS))
        d.ellipse([tx-int(26*SS), ty-tr+int(36*SS), tx+int(26*SS), ty-tr+int(88*SS)],
                  outline=(120, 80, 20), width=int(8*SS))
        for i, wdt in enumerate((0.55, 0.4)):
            yy = ty + int((i*70-20)*SS)
            d.line([tx-int(tr*wdt), yy, tx+int(tr*wdt), yy], fill=(120, 80, 20), width=int(14*SS))
    elif scene == "pit":
        # well ring on the right; pit on the left deepens with stage
        wx, wy = cx+int(300*SS), int(1560*SS)
        d.ellipse([wx-int(210*SS), wy-int(90*SS), wx+int(210*SS), wy+int(90*SS)], fill=(120, 116, 130))
        d.ellipse([wx-int(150*SS), wy-int(58*SS), wx+int(150*SS), wy+int(58*SS)], fill=(30, 44, 66))
        d.rectangle([wx-int(215*SS), wy, wx+int(215*SS), wy+int(190*SS)], fill=(104, 100, 116))
        px, py = cx-int(290*SS), int(1620*SS)
        pr = int((120 + 170*stage)*SS)
        d.ellipse([px-pr, py-int(pr*0.42), px+pr, py+int(pr*0.42)], fill=(16, 10, 20))
        d.ellipse([px-pr, py-int(pr*0.42), px+pr, py+int(pr*0.42)],
                  outline=(150, 104, 66), width=int(10*SS))
        # shovel stuck in a dirt mound between pit and well
        d.ellipse([cx-int(190*SS), int(1720*SS), cx+int(60*SS), int(1880*SS)], fill=(120, 84, 54))
        d.line([cx-int(60*SS), int(1740*SS), cx+int(90*SS), int(1420*SS)],
               fill=(160, 116, 70), width=int(20*SS))
        d.polygon([(cx+int(90*SS), int(1420*SS)), (cx+int(190*SS), int(1360*SS)),
                   (cx+int(150*SS), int(1480*SS))], fill=(170, 176, 186))
    elif scene == "clock":
        # tall clock; hands sweep and pendulum swings with stage
        import math
        d.rounded_rectangle([cx-int(250*SS), int(900*SS), cx+int(250*SS), int(1820*SS)],
                            radius=int(60*SS), fill=(92, 58, 40), outline=gold, width=int(8*SS))
        kx, ky, kr = cx, int(1180*SS), int(195*SS)
        d.ellipse([kx-kr, ky-kr, kx+kr, ky+kr], fill=cream, outline=gold, width=int(12*SS))
        for a in range(12):
            ang = a * math.pi / 6
            d.ellipse([kx+int((kr-34*SS)*math.sin(ang))-5*SS, ky-int((kr-34*SS)*math.cos(ang))-5*SS,
                       kx+int((kr-34*SS)*math.sin(ang))+5*SS, ky-int((kr-34*SS)*math.cos(ang))+5*SS],
                      fill=(90, 60, 40))
        ang = stage * 6 * math.pi
        d.line([kx, ky, kx+int(130*SS*math.sin(ang)), ky-int(130*SS*math.cos(ang))],
               fill=(60, 40, 60), width=int(14*SS))
        d.line([kx, ky, kx+int(88*SS*math.sin(ang/12)), ky-int(88*SS*math.cos(ang/12))],
               fill=(60, 40, 60), width=int(18*SS))
        swing = math.sin(stage * 4 * math.pi) * 90
        bx, by = cx+int(swing*SS), int(1660*SS)
        d.line([cx, int(1430*SS), bx, by], fill=gold, width=int(10*SS))
        d.ellipse([bx-int(58*SS), by-int(58*SS), bx+int(58*SS), by+int(58*SS)], fill=gold)
    if channel:
        base.chip(d, channel, SW/2, int(130*SS), rtl=rtl)
    y = int(300*SS)
    if heading:
        if rtl:
            fnt = base.F_HOOK(84) if big else base.F_HOOK(68)
        else:
            fnt = base.F_EN_B(84) if big else base.F_EN_B(68)
        lines = base.wrap(d, heading, fnt, SW - int(150*SS), rtl=rtl)
        # soft shadow for readability over the scene
        base.draw_lines(d, lines, fnt, SW/2+int(4*SS), y+int(4*SS), (20, 12, 28),
                        int(118*SS) if big else int(96*SS), rtl=rtl)
        y = base.draw_lines(d, lines, fnt, SW/2, y, base.WHITE,
                            int(118*SS) if big else int(96*SS), rtl=rtl)
        y += int(36*SS)
    if body:
        fnt = base.F_AR(50) if rtl else base.F_EN(48)
        lines = base.wrap(d, body, fnt, SW - int(190*SS), rtl=rtl)
        base.draw_lines(d, lines, fnt, SW/2, y, (255, 232, 200), int(82*SS), rtl=rtl)
    return img


def build_slides(spec):
    rtl = spec.get("rtl", is_ar(spec.get("hook", "")))
    silent = bool(spec.get("silent"))
    hook_min = 4.0 if silent else 3.0
    slide_min = 5.0 if silent else 4.0
    outro_min = 4.0 if silent else 3.5
    hook_shape = spec.get("shape")
    scene = spec.get("scene")
    def mk(heading, body, big=False, stage=0.0, shape=None, frac=0.5):
        if scene:
            return story_slide(spec.get("channel_ar", ""), heading, body,
                               scene, stage=stage, big=big, rtl=rtl)
        return text_slide(spec.get("channel_ar", ""), heading, body, rtl,
                          big=big, shape=shape, frac=frac)
    slides = [(mk(spec["hook"], spec.get("hook_body", ""), big=True,
                  stage=spec.get("stage", 0.15), shape=hook_shape,
                  frac=spec.get("frac", 0.5)),
               spec.get("hook_narration", spec["hook"]), hook_min)]
    for s in spec.get("slides", [])[:5]:
        slides.append((mk(s.get("heading", ""), s.get("body", ""),
                          stage=s.get("stage", 0.5),
                          shape=s.get("shape", hook_shape),
                          frac=s.get("frac", 0.5)),
                       s.get("narration", s.get("body") or s.get("heading", "")), slide_min))
    if spec.get("outro"):
        slides.append((mk(spec["outro"], "", big=True, stage=1.0,
                          shape=hook_shape, frac=spec.get("frac", 0.5)),
                       spec.get("outro_narration", spec["outro"]), outro_min))
    if spec.get("loop"):
        # Seamless loop: end on the opening slide so a Short replaying
        # returns to its start instead of cutting to black.
        slides.append((mk(spec["hook"], "", big=True,
                          stage=spec.get("stage", 0.15), shape=hook_shape,
                          frac=spec.get("frac", 0.5)),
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
                asyncio.run(base.tts(narration, voice, audio,
                                     rate=spec.get("rate", "-8%")))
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
