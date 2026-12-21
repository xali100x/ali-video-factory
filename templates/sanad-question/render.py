#!/usr/bin/env python3
"""Render one Sanad question video (1080x1920 MP4) from a JSON spec.

Usage:
  python render.py --batch batches/example.json --id example-001 --out out/example-001.mp4
  python render.py --spec spec.json --out out/video.mp4

Spec: {id, domain_ar, question_en, question_ar,
       options:[{letter,text_en,text_ar}], answer, explanation_ar, hook_ar}
"""
import argparse
import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "assets" / "fonts"
W, H = 1080, 1920
SS = 1.2  # supersample for smooth zoompan
SW, SH = int(W * SS), int(H * SS)

BG_TOP = (6, 42, 51)
BG_BOT = (3, 18, 26)
TEAL = (20, 184, 166)
TEAL_DARK = (10, 74, 84)
GOLD = (245, 197, 66)
WHITE = (245, 250, 250)
MUTED = (168, 205, 210)
CARD = (9, 52, 64)
GREEN = (34, 197, 94)

RAQM = features.check("raqm")
if not RAQM:
    import arabic_reshaper
    from bidi.algorithm import get_display


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), int(size * SS))


F_HOOK = lambda s=92: font("NotoKufiArabic-ExtraBold.ttf", s)
F_AR_B = lambda s=54: font("NotoSansArabic-Bold.ttf", s)
F_AR = lambda s=46: font("NotoSansArabic-Regular.ttf", s)
F_EN_B = lambda s=48: font("NotoSans-Bold.ttf", s)
F_EN = lambda s=42: font("NotoSans-Regular.ttf", s)


def shape_ar(text):
    if RAQM:
        return text
    return get_display(arabic_reshaper.reshape(text))


def text_w(draw, text, fnt, rtl=False):
    if rtl and RAQM:
        return draw.textlength(text, font=fnt, direction="rtl", language="ar")
    return draw.textlength(shape_ar(text) if rtl else text, font=fnt)


def wrap(draw, text, fnt, max_w, rtl=False):
    words = text.split()
    lines, cur = [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if text_w(draw, trial, fnt, rtl) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_lines(draw, lines, fnt, cx, y, fill, line_h, rtl=False, align="center"):
    for line in lines:
        w = text_w(draw, line, fnt, rtl)
        if align == "center":
            x = cx - w / 2
        elif align == "right":
            x = cx - w
        else:
            x = cx
        if rtl and RAQM:
            draw.text((x, y), line, font=fnt, fill=fill, direction="rtl", language="ar")
        else:
            draw.text((x, y), shape_ar(line) if rtl else line, font=fnt, fill=fill)
        y += line_h
    return y


def base_slide():
    img = Image.new("RGB", (SW, SH), BG_BOT)
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(SH):
        t = y / SH
        d.line([(0, y), (SW, y)], fill=tuple(
            int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t) for i in range(3)))
    # decorative circles
    d.ellipse([-int(260*SS), -int(260*SS), int(340*SS), int(340*SS)], fill=(20, 184, 166, 28))
    d.ellipse([SW-int(300*SS), SH-int(420*SS), SW+int(260*SS), SH+int(140*SS)], fill=(245, 197, 66, 20))
    # gold top bar
    d.rectangle([0, 0, SW, int(14*SS)], fill=GOLD)
    return img, d


def brand(d, y=None):
    y = y if y is not None else SH - int(210*SS)
    draw_lines(d, ["منصة سند - برومترك التمريض"], F_AR_B(40), SW/2, y, TEAL, int(56*SS), rtl=True)
    draw_lines(d, ["sanad-prometric.pages.dev"], F_EN(34), SW/2, y + int(58*SS), MUTED, int(44*SS))


def _has_ar(text):
    return any("\u0600" <= c <= "\u06ff" for c in text or "")


def chip(d, text, cx, y, fill=TEAL_DARK, txt=WHITE, size=40, rtl=True):
    # Pick the font by the text itself, not by the slide direction:
    # a Latin channel name on an RTL slide still needs a Latin font,
    # and the Arabic bold font has no Latin glyphs (tofu boxes).
    # Likewise the Kufi hook font lacks "." under raqm shaping, so
    # Arabic copy avoids a trailing Latin full stop.
    use_ar = _has_ar(text)
    fnt = F_AR_B(size) if use_ar else F_EN_B(size)
    rtl = rtl and use_ar
    w = text_w(d, text, fnt, rtl=rtl) + int(64*SS)
    h = int(76*SS)
    d.rounded_rectangle([cx-w/2, y, cx+w/2, y+h], radius=h/2, fill=fill,
                        outline=TEAL, width=int(3*SS))
    draw_lines(d, [text], fnt, cx, y + int(12*SS), txt, int(52*SS), rtl=rtl)
    return y + h


def card(d, x0, y0, x1, y1, fill=CARD, outline=(23, 94, 108), width=3):
    d.rounded_rectangle([x0, y0, x1, y1], radius=int(36*SS), fill=fill,
                        outline=outline, width=int(width*SS))


def slide_hook(spec):
    img, d = base_slide()
    y = chip(d, spec.get("domain_ar", "برومترك التمريض"), SW/2, int(300*SS))
    draw_lines(d, ["وش تسوي أول؟"], F_AR_B(52), SW/2, y + int(90*SS), GOLD, int(72*SS), rtl=True)
    lines = wrap(d, spec["hook_ar"], F_HOOK(96), SW - int(160*SS), rtl=True)
    draw_lines(d, lines, F_HOOK(96), SW/2, int(760*SS), WHITE, int(150*SS), rtl=True)
    draw_lines(d, ["اكتب إجابتك في التعليقات قبل الحل"], F_AR(46), SW/2, int(1400*SS), MUTED, int(64*SS), rtl=True)
    brand(d)
    return img


def slide_question(spec):
    img, d = base_slide()
    y = chip(d, spec.get("domain_ar", "برومترك التمريض"), SW/2, int(120*SS))
    y += int(50*SS)
    # English question card
    q_lines = wrap(d, spec["question_en"], F_EN_B(50), SW - int(220*SS))
    card_h = int(70*SS) + len(q_lines) * int(68*SS)
    card(d, int(60*SS), y, SW - int(60*SS), y + card_h)
    draw_lines(d, q_lines, F_EN_B(50), int(110*SS), y + int(34*SS), WHITE, int(68*SS), align="left")
    y += card_h + int(36*SS)
    # Arabic translation
    ar_lines = wrap(d, spec["question_ar"], F_AR_B(50), SW - int(180*SS), rtl=True)
    y = draw_lines(d, ar_lines, F_AR_B(50), SW/2, y, (190, 242, 235), int(76*SS), rtl=True)
    y += int(30*SS)
    # Options
    for opt in spec["options"]:
        oh = int(162*SS)
        card(d, int(60*SS), y, SW - int(60*SS), y + oh)
        # letter badge
        bx, by, br = int(120*SS), y + oh/2, int(44*SS)
        d.ellipse([bx-br, by-br, bx+br, by+br], fill=TEAL)
        lf = F_EN_B(52)
        lw = d.textlength(opt["letter"], font=lf)
        d.text((bx - lw/2, by - int(36*SS)), opt["letter"], font=lf, fill=(3, 30, 36))
        draw_lines(d, wrap(d, opt["text_en"], F_EN_B(44), SW - int(330*SS)),
                   F_EN_B(44), int(200*SS), y + int(22*SS), WHITE, int(56*SS), align="left")
        if opt.get("text_ar"):
            draw_lines(d, [opt["text_ar"]], F_AR(40), SW - int(110*SS),
                       y + int(92*SS), MUTED, int(54*SS), rtl=True, align="right")
        y += oh + int(26*SS)
    brand(d)
    return img


def slide_answer(spec):
    img, d = base_slide()
    correct = next(o for o in spec["options"] if o["letter"] == spec["answer"])
    y = chip(d, "الإجابة الصحيحة", SW/2, int(220*SS), fill=(8, 80, 52), txt=(187, 247, 208))
    y += int(70*SS)
    card(d, int(60*SS), y, SW - int(60*SS), y + int(240*SS),
         fill=(7, 58, 44), outline=GREEN, width=5)
    draw_lines(d, [f"{correct['letter']}  {correct['text_en']}"],
               F_EN_B(64), SW/2, y + int(46*SS), WHITE, int(84*SS))
    if correct.get("text_ar"):
        draw_lines(d, [correct["text_ar"]], F_AR_B(54), SW/2, y + int(140*SS),
                   (187, 247, 208), int(76*SS), rtl=True)
    y += int(330*SS)
    draw_lines(d, ["ليش؟"], F_HOOK(72), SW/2, y, GOLD, int(100*SS), rtl=True)
    y += int(140*SS)
    lines = wrap(d, spec["explanation_ar"], F_AR(52), SW - int(180*SS), rtl=True)
    draw_lines(d, lines, F_AR(52), SW/2, y, WHITE, int(84*SS), rtl=True)
    brand(d)
    return img


def slide_outro(spec):
    img, d = base_slide()
    draw_lines(d, ["منصة سند"], F_HOOK(130), SW/2, int(430*SS), WHITE, int(180*SS), rtl=True)
    draw_lines(d, ["برومترك التمريض السعودي"], F_AR_B(56), SW/2, int(640*SS), TEAL, int(80*SS), rtl=True)
    lines = wrap(d, "١٤٥٩ سؤال بشرح وترجمة عربية وتجربة مجانية ٣٠ سؤال",
                 F_AR(52), SW - int(200*SS), rtl=True)
    draw_lines(d, lines, F_AR(52), SW/2, int(830*SS), WHITE, int(82*SS), rtl=True)
    y = chip(d, "سعر التأسيس ٢٩ ريال سعودي شهريًا", SW/2, int(1120*SS),
             fill=(90, 70, 8), txt=(254, 240, 180), size=46)
    draw_lines(d, ["أو ٧٩ ريال سعودي لثلاثة شهور لأول ٥٠ مشترك"],
               F_AR(44), SW/2, y + int(40*SS), MUTED, int(62*SS), rtl=True)
    draw_lines(d, ["sanad-prometric.pages.dev"], F_EN_B(52), SW/2, int(1420*SS), GOLD, int(70*SS))
    draw_lines(d, ["منصة مستقلة، غير تابعة للهيئة السعودية للتخصصات الصحية"],
               F_AR(34), SW/2, SH - int(140*SS), MUTED, int(48*SS), rtl=True)
    return img


async def tts(text, voice, out_path, rate="-8%"):
    import os
    import ssl

    import edge_tts
    import edge_tts.communicate as _comm
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    ca = os.environ.get("SSL_CERT_FILE")
    if ca and Path(ca).exists():
        # Respect a custom CA bundle (e.g. local egress proxy) that
        # edge-tts would otherwise ignore in favour of certifi.
        _comm.SSL_CTX = ssl.create_default_context(cafile=ca)
    if os.environ.get("TTS_FALLBACK") == "silence":
        # Local visual testing only (e.g. behind a proxy that breaks
        # WebSockets). Never set this in Actions/production renders.
        est = max(2.5, len(text) / 14)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
             "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{est:.2f}",
             "-c:a", "libmp3lame", str(out_path)], check=True)
        return
    last = None
    for attempt in range(3):
        try:
            await edge_tts.Communicate(text, voice, rate=rate, proxy=proxy).save(str(out_path))
            return
        except Exception as exc:  # transient network/proxy failures
            last = exc
            await asyncio.sleep(2 * (attempt + 1))
    raise last


def probe_duration(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], text=True)
    return float(out.strip())


def run(cmd):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True)


def render(spec, out_path, voice="ar-SA-HamedNeural"):
    voice = spec.get("voice", voice)
    rate = spec.get("rate", "-8%")
    slides = [
        (slide_hook(spec), spec.get("narration_hook", spec["hook_ar"]), 2.5),
        (slide_question(spec),
         spec.get("narration_question",
                  spec["question_ar"] + " وش تختار؟ اكتب إجابتك بالتعليقات."), 5.0),
        (slide_answer(spec),
         spec.get("narration_answer",
                  f"الإجابة الصح {spec['answer']}. {spec['explanation_ar']}"), 4.0),
        (slide_outro(spec),
         spec.get("narration_outro",
                  "منصة سند. ألف وأربعمية وتسعة وخمسين سؤال بشرح عربي. "
                  "تجربة مجانية، وسعر التأسيس تسعة وعشرين ريال بالشهر. الرابط بالبايو."), 4.0),
    ]
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        segments = []
        for i, (img, narration, min_dur) in enumerate(slides):
            png = tmp / f"slide{i}.png"
            img.save(png)
            mp3 = tmp / f"voice{i}.mp3"
            asyncio.run(tts(narration, voice, mp3, rate))
            dur = max(min_dur, probe_duration(mp3) + 0.7)
            frames = int(dur * 30)
            seg = tmp / f"seg{i}.mp4"
            vf = (f"scale={SW}:{SH},zoompan=z='min(1+0.0006*on,1.07)'"
                  f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                  f":d={frames}:s={W}x{H}:fps=30,format=yuv420p")
            run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", png,
                 "-i", mp3, "-vf", vf, "-t", f"{dur:.2f}",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                 "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                 "-af", "apad", "-shortest", seg])
            segments.append(seg)
        concat = tmp / "concat.txt"
        concat.write_text("".join(f"file '{s}'\n" for s in segments))
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", concat, "-c", "copy", "-movflags", "+faststart", out_path])
    print(f"OK {out_path} duration={probe_duration(out_path):.1f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", help="batch JSON file (list of specs)")
    ap.add_argument("--id", help="spec id inside batch")
    ap.add_argument("--spec", help="single spec JSON file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice", default="ar-SA-HamedNeural")
    args = ap.parse_args()
    if args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    else:
        batch = json.loads(Path(args.batch).read_text(encoding="utf-8"))
        spec = next(s for s in batch if s["id"] == args.id)
    render(spec, args.out, args.voice)


if __name__ == "__main__":
    main()
