import subprocess

from PIL import Image, ImageDraw, ImageFont

from .config import CROSSFADE, FORMATS, FPS, GAP

FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def _run(args):
    p = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *map(str, args)],
                       capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"ffmpeg failed:\n{p.stderr[-1500:]}")


def _chunks(text, size):
    """Split narration into short captions, breaking after punctuation."""
    out, cur = [], []
    for word in text.split():
        cur.append(word)
        if len(cur) >= size or (len(cur) >= 3 and word[-1] in ".,!?;:।"):
            out.append(" ".join(cur))
            cur = []
    if len(cur) == 1 and out:
        out[-1] += " " + cur[0]
    elif cur:
        out.append(" ".join(cur))
    return out


def _caption(text, w, h, lang, path):
    if lang == "hi":
        return _caption_macos(text, w, h, path)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT, 72 if h > w else 60)
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and draw.textlength(trial, font=font) > w * 0.82:
            lines.append(line)
            line = word
        else:
            line = trial
    lines.append(line)
    # Reels: stay above the app's own buttons and text. Wide: lower third.
    y = h * (0.68 if h > w else 0.86)
    draw.multiline_text((w / 2, y), "\n".join(lines), font=font, anchor="mm", align="center",
                        spacing=14, fill="white", stroke_width=6, stroke_fill="black")
    img.save(path)


def _caption_macos(text, w, h, path):
    """Pillow cannot join Devanagari letters here, so let macOS draw them."""
    import AppKit as A
    rep = A.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, w, h, 8, 4, True, False, A.NSCalibratedRGBColorSpace, 0, 0)
    size = 76 if h > w else 64
    font = (A.NSFont.fontWithName_size_("KohinoorDevanagari-Semibold", size)
            or A.NSFont.boldSystemFontOfSize_(size))
    style = A.NSMutableParagraphStyle.alloc().init()
    style.setAlignment_(A.NSTextAlignmentCenter)
    fill = {A.NSFontAttributeName: font, A.NSParagraphStyleAttributeName: style,
            A.NSForegroundColorAttributeName: A.NSColor.whiteColor()}
    edge = {**fill, A.NSStrokeColorAttributeName: A.NSColor.blackColor(),
            A.NSStrokeWidthAttributeName: 16.0}
    A.NSGraphicsContext.saveGraphicsState()
    A.NSGraphicsContext.setCurrentContext_(
        A.NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
    for attrs in (edge, fill):  # outline first, then the white text on top
        line = A.NSAttributedString.alloc().initWithString_attributes_(text, attrs)
        options = A.NSStringDrawingUsesLineFragmentOrigin
        need = line.boundingRectWithSize_options_((w * 0.84, h), options).size.height
        middle = h * (1 - (0.68 if h > w else 0.86))  # AppKit measures y from the bottom
        line.drawWithRect_options_(((w * 0.08, middle - need / 2), (w * 0.84, need)), options)
    A.NSGraphicsContext.restoreGraphicsState()
    rep.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, None
        ).writeToFile_atomically_(str(path), True)


def _scene(n, image, narration, audio_len, length, fmt, lang, work, captions):
    w, h, _ = FORMATS[fmt]
    frames = round(length * FPS)
    # Enlarge first so that zoompan's whole-pixel steps do not shake
    W, H = w * 2, h * 2
    zoom = f"1+0.12*on/{frames}" if n % 2 else f"1.12-0.12*on/{frames}"
    graph = [f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
             f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
             f"d={frames}:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p[v0]"]
    inputs, last = ["-i", image], "v0"
    if captions:
        parts = _chunks(narration, 5 if h > w else 8)
        total, t = sum(map(len, parts)), 0.0
        for i, part in enumerate(parts, 1):
            png = work / f"{fmt}-{n:02d}-cap{i:02d}.png"
            _caption(part, w, h, lang, png)
            end = t + audio_len * len(part) / total
            inputs += ["-i", png]
            graph.append(f"[{last}][{i}:v]overlay=0:0:format=auto:"
                         f"enable='gte(t,{t:.3f})*lt(t,{end:.3f})'[v{i}]")
            last, t = f"v{i}", end
    graph.append(f"[{last}]format=yuv420p[out]")
    path = work / f"{fmt}-{n:02d}.mp4"
    _run([*inputs, "-filter_complex", ";".join(graph), "-map", "[out]", "-frames:v", frames,
          "-r", FPS, "-c:v", "libx264", "-preset", "veryfast", "-crf", 16, path])
    return path


def render(script, photos, voices, fmt, work, out, captions=True, log=print):
    work.mkdir(parents=True, exist_ok=True)
    count = len(photos)
    slots = [seconds + GAP for _, seconds in voices]
    clips = []
    for n, (photo, scene, (_, seconds)) in enumerate(
            zip(photos, script["scenes"], voices), 1):
        # Extra tail that overlaps with the next scene's crossfade
        length = slots[n - 1] + (CROSSFADE if n < count else 0)
        clips.append(_scene(n, photo, scene["narration"], seconds, length, fmt,
                            script["lang"], work, captions))
        log(f"  {fmt} scene {n}/{count}")

    inputs = []
    for p in [*clips, *(path for path, _ in voices)]:
        inputs += ["-i", p]
    graph = [f"[{i}:v]settb=AVTB,fps={FPS}[s{i}]" for i in range(count)]
    last, t = "s0", 0.0
    for i in range(1, count):
        t += slots[i - 1]
        graph.append(f"[{last}][s{i}]xfade=transition=fade:duration={CROSSFADE}:"
                     f"offset={t:.3f}[x{i}]")
        last = f"x{i}"
    for i, slot in enumerate(slots):
        graph.append(f"[{count + i}:a]aresample=48000,apad,atrim=0:{slot:.3f}[a{i}]")
    graph.append("".join(f"[a{i}]" for i in range(count))
                 + f"concat=n={count}:v=0:a=1,loudnorm=I=-14:TP=-1.5,aresample=48000[a]")
    _run([*inputs, "-filter_complex", ";".join(graph), "-map", f"[{last}]", "-map", "[a]",
          "-c:v", "libx264", "-preset", "medium", "-crf", 20, "-pix_fmt", "yuv420p",
          "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
