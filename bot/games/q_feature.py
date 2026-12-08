from functools import lru_cache
import logging
import os
import re
import io
import unicodedata
import shutil
import asyncio
import tempfile
import subprocess
import traceback
import urllib.request

from PIL import Image, ImageDraw, ImageFont
from telethon import events, types
from telethon.helpers import add_surrogate
from telethon.tl import functions


client = None
_is_allowed = None

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the bot/ folder (emoji cache, fonts)
LOCK = asyncio.Lock()

S = 2
FS = 22 * S
LH = int(FS * 1.35)
PAD = 10 * S
AV = 40 * S
G = 6 * S
MAXW = 300 * S
MH = 300 * S
P = os.environ.get("PREFIX", "")
FP = (
    D + "/fonts/",
    "/system/fonts/",
    P + "/share/fonts/TTF/",
    P + "/share/fonts/",
    "/usr/share/fonts/truetype/dejavu/",
    "/usr/share/fonts/truetype/noto/",
    "/usr/share/fonts/truetype/roboto/",
    "/usr/share/fonts/TTF/",
)
FONTS = {
    "reg": ["Roboto-Regular.ttf", "DroidSans.ttf", "DejaVuSans.ttf"],
    "it": ["Roboto-Italic.ttf", "DejaVuSans-Oblique.ttf"],
    "mono": ["DroidSansMono.ttf", "CutiveMono.ttf", "DejaVuSansMono.ttf"],
    "dev": ["NotoSansDevanagari-Regular.ttf"],
    "tam": ["NotoSansTamil-Regular.ttf"],
    "ara": ["NotoNaskhArabic-Regular.ttf", "NotoSansArabic-Regular.ttf"],
    "cjk": ["NotoSansCJK-Regular.ttc", "DroidSansFallback.ttf", "NotoSansCJKjp-Regular.otf"],
    "math": ["NotoSansMath-Regular.ttf"],
    "sym": ["NotoSansSymbols-Regular.ttf", "NotoSansSymbols-Regular-Subset.ttf"],
    "sym2": ["NotoSansSymbols2-Regular.ttf"],
    "dj": ["DejaVuSans.ttf"],
}
NC = [
    (255, 129, 111),
    (255, 181, 86),
    (188, 150, 255),
    (118, 214, 125),
    (98, 213, 222),
    (110, 175, 255),
    (255, 134, 178),
]


@lru_cache(None)
def path_of(k):
    if k.startswith("/"):
        return k
    for n in FONTS.get(k, []):
        for b in FP:
            if os.path.exists(b + n):
                return b + n


@lru_cache(None)
def F(k):
    for kk in (k, "reg"):
        p = path_of(kk)
        if p:
            try:
                return ImageFont.truetype(p, FS)
            except Exception as exc:
                logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
    return ImageFont.load_default(FS)


@lru_cache(None)
def cmap(path):
    try:
        from fontTools.ttLib import TTFont

        return set(TTFont(path, fontNumber=0).getBestCmap())
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return None


@lru_cache(None)
def has(k, c):
    p = path_of(k)
    if not p:
        return False
    m = cmap(p)
    if m is not None:
        return ord(c) in m
    try:
        f = F(k)
        return f.getmask(c).tobytes() != f.getmask("\U0010ffff").tobytes()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return False


CE = {}
CEID = {}
os.makedirs(D + "/emoji", exist_ok=True)


@lru_cache(None)
def emo(ch):
    sz = int(FS * 1.2)
    if ch in CE:
        im = CE[ch]
        return im.resize((sz, sz), Image.LANCZOS) if im else None
    cp = f"{ord(ch):x}"
    f = f"{D}/emoji/{cp}.png"
    if not os.path.exists(f) and not os.path.exists(f + ".none"):
        A = "https://cdn.jsdelivr.net/npm/emoji-datasource-apple@15.0.1/img/apple/64/"
        for u in (
            A + cp + ".png",
            A + cp + "-fe0f.png",
            f"https://cdn.jsdelivr.net/gh/jdecked/twemoji@15.1.0/assets/72x72/{cp}.png",
        ):
            try:
                b = urllib.request.urlopen(
                    urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=6
                ).read()
                tmp = f + ".part"
                with open(tmp, "wb") as fh:
                    fh.write(b)
                os.replace(tmp, f)  # never leave a half-written image in the cache
                break
            except Exception as exc:
                logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
        else:
            open(f + ".none", "w").close()
    try:
        return Image.open(f).convert("RGBA").resize((sz, sz), Image.LANCZOS)
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return None


def is_emo(c):
    o = ord(c)
    return o >= 0x1F000 or 0x2600 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF or 0xE000 <= o <= 0xF8FF


FALL = ["dev", "tam", "ara", "math", "sym", "sym2", "cjk", "dj"]


@lru_cache(None)
def all_fonts():
    out = []
    for b in FP:
        try:
            out += [
                b + n
                for n in sorted(os.listdir(b))
                if n.lower().endswith((".ttf", ".otf", ".ttc")) and "emoji" not in n.lower()
            ]
        except Exception as exc:
            logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
    return out


@lru_cache(None)
def anyfont(c):
    for p in all_fonts():
        m = cmap(p)
        if m and ord(c) in m:
            return p


def norm(c):
    if c.isspace() or ord(c) < 32 or is_emo(c) or any(has(k, c) for k in ["reg"] + FALL) or anyfont(c):
        return c
    n = unicodedata.normalize("NFKC", c)
    return n if len(n) == 1 else c


def fk_of(c, s):
    if is_emo(c):
        return "emoji"
    base = "mono" if s & 4 else ("it" if s & 2 else "reg")
    if c.isspace():
        return base
    for k in [base, "reg"] + FALL:
        if has(k, c):
            return k
    return anyfont(c) or base


def prep(c, st):
    n = unicodedata.name(c, "")
    if 0x1D400 <= ord(c) <= 0x1D7FF or n.startswith(("SCRIPT ", "BLACK-LETTER ", "DOUBLE-STRUCK ")):
        r = unicodedata.normalize("NFKC", c)
        if len(r) == 1 and r != c:
            fl = (
                (1 if any(w in n for w in ("BOLD", "FRAKTUR", "BLACK-LETTER", "DOUBLE-STRUCK")) else 0)
                | (2 if ("ITALIC" in n or "SCRIPT" in n) else 0)
                | (4 if "MONOSPACE" in n else 0)
            )
            return r, st | fl
    return norm(c), st


async def fetch_ce(ids):
    ids = {i for i in ids if i not in CEID}
    if not ids:
        return
    for i in ids:
        CEID[i] = chr(0xE000 + len(CEID))
        CE[CEID[i]] = None
    try:
        docs = await client(functions.messages.GetCustomEmojiDocumentsRequest(document_id=list(ids)))
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return
    for dc in docs:
        try:
            if dc.mime_type == "image/webp":
                b = await client.download_media(dc, file=bytes)
            else:
                b = await client.download_media(dc, file=bytes, thumb=-1)
            CE[CEID[dc.id]] = Image.open(io.BytesIO(b)).convert("RGBA")
        except Exception as exc:
            logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)


async def prefetch(m):
    await fetch_ce([e.document_id for e in (m.entities or []) if isinstance(e, types.MessageEntityCustomEmoji)])


def rw(r):
    fk, st, s = r
    return len(s) * int(FS * 1.2) if fk == "emoji" else F(fk).getlength(s) + (2 if st & 1 else 0)


lw = lambda l: sum(map(rw, l))


def chars_of(m, force):
    s = add_surrogate(m.message or "")
    st = [0] * len(s)
    ce = {}
    fl = {
        types.MessageEntityBold: 1,
        types.MessageEntityItalic: 2,
        types.MessageEntityCode: 4,
        types.MessageEntityPre: 4,
    }
    for e in m.entities or []:
        if isinstance(e, types.MessageEntityCustomEmoji):
            if CE.get(CEID.get(e.document_id)) is not None:
                ce[e.offset] = (CEID[e.document_id], e.length)
            continue
        f = fl.get(type(e), 0)
        for i in range(e.offset, min(len(s), e.offset + e.length)):
            st[i] |= f
    out = []
    i = 0
    while i < len(s):
        if i in ce:
            out.append((ce[i][0], st[i] | force))
            i += ce[i][1]
            continue
        hi = "\ud800" <= s[i] <= "\udbff" and i + 1 < len(s)
        c = s[i : i + 2].encode("utf-16", "surrogatepass").decode("utf-16") if hi else s[i]
        if c not in "\ufe0f\u200d":
            out.append(prep(c, st[i] | force))
        i += 2 if hi else 1
    return out


def wrap(chars, maxw):
    words = []
    cur = []
    for c, st in chars:
        if c in " \n\t":
            if cur:
                words.append(cur)
                cur = []
            words.append(c)
            continue
        k = fk_of(c, st)
        if cur and cur[-1][:2] == [k, st]:
            cur[-1][2] += c
        else:
            cur.append([k, st, c])
    if cur:
        words.append(cur)
    lines = [[]]
    x = 0
    for w in words:
        if w == "\n":
            lines.append([])
            x = 0
            continue
        if isinstance(w, str):
            if lines[-1]:
                lines[-1].append(["reg", 0, " "])
                x += F("reg").getlength(" ")
            continue
        parts = [w] if lw(w) <= maxw else [[[r[0], r[1], ch]] for r in w for ch in r[2]]
        for p in parts:
            pw = lw(p)
            if x + pw > maxw and lines[-1]:
                while lines[-1] and lines[-1][-1][2] == " ":
                    lines[-1].pop()
                lines.append([])
                x = 0
            lines[-1] += p
            x += pw
    return lines


def line_of(t, maxw, st=0):
    return wrap([prep(c, st) for c in t.replace("\n", " ") if c not in "\ufe0f\u200d"], maxw)[0]


def txt(t, w, st=0, n=99):
    return wrap([prep(c, st) for c in t if c not in "\ufe0f\u200d"], w)[:n]


def draw_line(cv, d, line, x, base, col):
    for fk, st, s in line:
        if fk == "emoji":
            for ch in s:
                im = emo(ch)
                if im:
                    cv.paste(im, (int(x), int(base - FS * 0.95)), im)
                elif ch not in CE:
                    d.text((x, base), ch, font=F("dj"), fill=col, anchor="ls")
                x += FS * 1.2
        else:
            d.text((x, base), s, font=F(fk), fill=col, anchor="ls", stroke_width=1 if st & 1 else 0, stroke_fill=col)
            x += rw([fk, st, s])


def _clean(t):
    # Drop broken half-surrogates from fancy-font names; valid fonts and emoji stay.
    return (t or "").encode("utf-16", "surrogatepass").decode("utf-16", "ignore")


def nm(s):
    if s is None:
        return "Unknown"
    if hasattr(s, "title"):
        return _clean(s.title)
    return _clean(" ".join(filter(None, [s.first_name, s.last_name])) or s.username or "Deleted")


async def avatar(snd, name, col):
    im = None
    try:
        b = await client.download_profile_photo(snd, file=bytes)
        if b:
            im = Image.open(io.BytesIO(b)).convert("RGBA")
    except Exception as exc:
        logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
    if im is None:
        im = Image.new("RGBA", (AV, AV), col)
        ImageDraw.Draw(im).text(
            (AV / 2, AV / 2), (name[:1] or "?").upper(), font=F(fk_of(name[:1] or "?", 0)), fill="white", anchor="mm"
        )
    im = im.resize((AV, AV), Image.LANCZOS)
    mk = Image.new("L", (AV, AV), 0)
    ImageDraw.Draw(mk).ellipse((0, 0, AV - 1, AV - 1), fill=255)
    im.putalpha(mk)
    return im


async def media(m, tmp):
    try:
        if m.photo:
            return Image.open(io.BytesIO(await m.download_media(bytes))).convert("RGBA"), None
        d = m.document
        if not d or not (m.sticker or m.gif or m.video or m.video_note):
            return None, None
        thumb = None
        try:
            tb = await client.download_media(m, file=bytes, thumb=-1)
            if tb:
                thumb = Image.open(io.BytesIO(tb)).convert("RGBA")
        except Exception as exc:
            logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
        if d.mime_type == "image/webp":
            return Image.open(io.BytesIO(await m.download_media(bytes))).convert("RGBA"), None
        if d.mime_type == "application/x-tgsticker":
            return thumb, None
        if thumb is None:
            for a in d.attributes:
                if isinstance(a, (types.DocumentAttributeVideo, types.DocumentAttributeImageSize)):
                    thumb = Image.new("RGBA", (a.w, a.h), (60, 60, 60, 255))
        vid = None
        if d.size <= 20 * 2**20:
            vid = await client.download_media(m, file=os.path.join(tmp, f"v{m.id}"))
        return thumb, vid
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        traceback.print_exc()
        return None, None


async def render(m, o, tmp):
    try:
        snd = await m.get_sender()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        snd = None
    name = nm(snd)
    col = NC[(getattr(snd, "id", 0) or 0) % 7]
    es = getattr(getattr(snd, "emoji_status", None), "document_id", None)
    if es:
        await fetch_ce([es])
        ec = CEID.get(es)
        if ec and CE.get(ec) is not None:
            name += " " + ec
    bg = o["bg"] or ((255, 255, 255) if o["l"] else (34, 26, 48))
    lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    fg = (0, 0, 0) if lum > 150 else (255, 255, 255)
    sub = (110, 110, 120) if lum > 150 else (170, 170, 185)
    still, vid = await media(m, tmp)
    await prefetch(m)
    chars = chars_of(m, o["b"] | (o["i"] << 1))
    if still is None and m.document and not (m.sticker or m.gif or m.video or m.video_note):
        fn = (m.file.name if m.file else None) or ("Voice message" if m.voice else "Audio" if m.audio else "File")
        chars = [prep(c, 1) for c in "\U0001f4c4 " + fn] + ([prep("\n", 0)] if chars else []) + chars
    if not chars and still is None:
        chars = [(c, 0) for c in ("Unsupported message" if m.media else " ")]
    # Fetch missing emoji images in worker threads (in parallel) before drawing, so the
    # blocking downloads don't stall the bot's event loop. Cached files make this instant later.
    warm = {c for c, _ in chars if isinstance(c, str) and len(c) == 1 and is_emo(c)}
    if warm:
        await asyncio.gather(*(asyncio.to_thread(emo, c) for c in warm), return_exceptions=True)
    nl = line_of(name, MAXW, 1)
    rp = None
    if o["r"] and m.is_reply:
        try:
            r = await m.get_reply_message()
            if r:
                rs = await r.get_sender()
                rt = (r.message or "").split("\n")[0] or (
                    "Photo"
                    if r.photo
                    else "Sticker"
                    if r.sticker
                    else "GIF"
                    if r.gif
                    else "Video"
                    if r.video
                    else "Media"
                )
                rp = (line_of(nm(rs), MAXW - 8 * S, 1), line_of(rt, MAXW - 8 * S), NC[(getattr(rs, "id", 0) or 0) % 7])
        except Exception as exc:
            logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
    tl = wrap(chars, MAXW) if chars else []
    pv = []
    wp = getattr(m.media, "webpage", None) if m.media else None
    if isinstance(wp, types.WebPage):
        for t, st, n, c in ((wp.site_name, 1, 1, col), (wp.title, 1, 2, fg), (wp.description, 0, 3, sub)):
            if t:
                pv += [(l, c) for l in txt(t, MAXW - 8 * S, st, n)]
    mw = mh = 0
    if still:
        w, h = still.size
        sc = min(MAXW / w, MH / h)
        mw, mh = max(2, int(w * sc)), max(2, int(h * sc))
    ws = (
        [lw(nl), mw, 60]
        + [lw(l) for l in tl]
        + ([max(lw(rp[0]), lw(rp[1])) + 8 * S] if rp else [])
        + ([max(lw(l) for l, _ in pv) + 8 * S] if pv else [])
    )
    cw = int(min(max(ws), MAXW + 10 * S))
    bw = cw + 2 * PAD
    bh = (
        PAD
        + LH
        + (2 * LH + G if rp else 0)
        + len(tl) * LH
        + (G + len(pv) * LH if pv else 0)
        + (mh + (G if (tl or pv) else 0) if still else 0)
        + PAD
    )
    cvw, cvh = AV + G + bw, max(bh, AV)
    bx = AV + G
    cv = Image.new("RGBA", (cvw, cvh), (0, 0, 0, 0))
    d = ImageDraw.Draw(cv)
    d.rounded_rectangle((bx, 0, bx + bw - 1, bh - 1), radius=18 * S, fill=bg)
    cv.alpha_composite(await avatar(snd, name, col), (0, cvh - AV))
    y = PAD
    draw_line(cv, d, nl, bx + PAD, y + FS, col)
    y += LH
    if rp:
        d.rectangle((bx + PAD, y + 4, bx + PAD + 2 * S, y + 2 * LH - 4), fill=rp[2])
        draw_line(cv, d, rp[0], bx + PAD + 8 * S, y + FS, rp[2])
        draw_line(cv, d, rp[1], bx + PAD + 8 * S, y + LH + FS, sub)
        y += 2 * LH + G
    ov = []

    def put_img(y):
        im = still.resize((mw, mh), Image.LANCZOS)
        cv.paste(im, (bx + PAD, y), im)
        if vid:
            ov.append((bx + PAD, y, mw, mh, vid))

    if still and not pv:
        put_img(y)
        y += mh + (G if tl else 0)
    for l in tl:
        draw_line(cv, d, l, bx + PAD, y + FS, fg)
        y += LH
    if pv:
        y += G
        d.rectangle((bx + PAD, y + 2, bx + PAD + 2 * S, y + len(pv) * LH - 2), fill=col)
        for l, c in pv:
            draw_line(cv, d, l, bx + PAD + 8 * S, y + FS, c)
            y += LH
        if still:
            put_img(y + G)
    return cv, ov


def _ffmpeg_exe():
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        logging.warning("Unexpected error in %s", __name__, exc_info=True)
        return "ffmpeg"


def webm(base, vids, out):
    inp = ["-framerate", "30", "-loop", "1", "-i", base]
    fc = []
    last = "0:v"
    for i, (x, y, w, h, p) in enumerate(vids, 1):
        inp += ["-stream_loop", "-1", "-i", p]
        fc.append(f"[{i}:v]fps=30,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=rgba[v{i}]")
        fc.append(f"[{last}][v{i}]overlay={x}:{y}:format=auto[o{i}]")
        last = f"o{i}"
    for crf in (34, 42, 50, 58):
        try:
            r = subprocess.run(
                [
                    _ffmpeg_exe(),
                    "-y",
                    *inp,
                    "-filter_complex",
                    ";".join(fc),
                    "-map",
                    f"[{last}]",
                    "-t",
                    "3",
                    "-an",
                    "-c:v",
                    "libvpx-vp9",
                    "-pix_fmt",
                    "yuva420p",
                    "-b:v",
                    "0",
                    "-crf",
                    str(crf),
                    "-deadline",
                    "good",
                    "-cpu-used",
                    "4",
                    out,
                ],
                capture_output=True,
                timeout=90,
                check=False,
            )
        except (subprocess.TimeoutExpired, OSError):
            return False  # stuck or missing encoder: fall back to a still sticker
        if r.returncode == 0 and os.path.getsize(out) <= 256000:
            return True
    return False


async def quote(ev):
    """Create a Quotely-style sticker from a replied message or message range."""
    if _is_allowed is not None:
        try:
            if not await _is_allowed(ev):
                return await ev.reply(
                    "🌸 <b>ᴍɪᴋᴀꜱᴀ</b>\n<blockquote>⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴍᴏᴅs ᴄᴀɴ ᴜsᴇ /q.</blockquote>", parse_mode="html"
                )
        except Exception:
            logging.warning("Unexpected error in %s", __name__, exc_info=True)
            return await ev.reply(
                "🌸 <b>ᴍɪᴋᴀꜱᴀ</b>\n<blockquote>⚠️ ᴄᴏᴜʟᴅɴ’ᴛ ᴠᴇʀɪꜰʏ ᴘᴇʀᴍɪssɪᴏɴs.</blockquote>", parse_mode="html"
            )
    o = {"b": 0, "i": 0, "r": 0, "l": 0, "n": 1, "bg": None}
    for a in (ev.pattern_match.group(1) or "").lower().split():
        if a.isdigit():
            o["n"] = max(1, min(int(a), 10))
        elif a in ("b", "i", "r", "l"):
            o[a] = 1
        elif re.fullmatch(r"#[0-9a-f]{6}", a):
            o["bg"] = tuple(int(a[k : k + 2], 16) for k in (1, 3, 5))
    rep = await ev.get_reply_message()
    if not rep:
        return await ev.reply(
            "🌸 <b>ᴍɪᴋᴀꜱᴀ</b>\n<blockquote>↩️ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇssᴀɢᴇ ᴡɪᴛʜ /q.</blockquote>", parse_mode="html"
        )
    async with LOCK:
        tmp = tempfile.mkdtemp()
        progress = None
        try:
            progress = await ev.reply(
                "🌸 <b>ᴍɪᴋᴀꜱᴀ</b>\n<blockquote>▰▱▱▱▱  𝟸𝟶%\nᴘʀᴇᴘᴀʀɪɴɢ ᴛʜᴇ ǫᴜᴏᴛᴇ…</blockquote>", parse_mode="html"
            )
            if o["n"] == 1:
                msgs = [rep]
            else:
                got = await client.get_messages(ev.chat_id, ids=list(range(rep.id, rep.id + o["n"] + 6)))
                msgs = [
                    m for m in got if m and m.id != ev.id and not getattr(m, "out", False) and (m.message or m.media)
                ][: o["n"]]
                if not msgs:
                    msgs = [rep]
            if progress:
                await progress.edit(
                    "🌸 <b>ᴍɪᴋᴀꜱᴀ</b>\n<blockquote>▰▰▱▱▱  𝟺𝟶%\nʀᴇɴᴅᴇʀɪɴɢ ᴍᴇssᴀɢᴇs…</blockquote>", parse_mode="html"
                )
            parts = []
            for i, m in enumerate(msgs):
                parts.append(await render(m, o, tmp))
                if progress and len(msgs) > 1:
                    pct = 40 + int(35 * (i + 1) / len(msgs))
                    filled = max(1, min(5, pct // 20))
                    try:
                        await progress.edit(
                            f"🌸 <b>ᴍɪᴋᴀꜱᴀ</b>\n<blockquote>{'▰' * filled}{'▱' * (5 - filled)}  {pct}%\nʀᴇɴᴅᴇʀɪɴɢ ᴍᴇssᴀɢᴇs…</blockquote>",
                            parse_mode="html",
                        )
                    except Exception as exc:
                        logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
            if progress:
                await progress.edit(
                    "🌸 <b>ᴍɪᴋᴀꜱᴀ</b>\n<blockquote>▰▰▰▰▱  𝟾𝟶%\nᴍᴀᴋɪɴɢ ʏᴏᴜʀ sᴛɪᴄᴋᴇʀ…</blockquote>", parse_mode="html"
                )
            PD = 10 * S
            W = max(c.width for c, _ in parts) + 2 * PD
            H = sum(c.height for c, _ in parts) + G * (len(parts) - 1) + 2 * PD
            canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            y = PD
            vids = []
            for cv, ov in parts:
                canvas.alpha_composite(cv, (PD, y))
                vids += [(x + PD, y + yy, w, h, p) for x, yy, w, h, p in ov]
                y += cv.height + G
            k = 512 / max(W, H)
            ev_ = lambda v: max(2, round(v / 2) * 2)
            nw, nh = (512, ev_(H * k)) if W >= H else (ev_(W * k), 512)
            canvas = canvas.resize((nw, nh), Image.LANCZOS)
            vids = [(int(x * k), int(yy * k), max(2, int(w * k)), max(2, int(h * k)), p) for x, yy, w, h, p in vids]
            st = types.DocumentAttributeSticker(alt="💬", stickerset=types.InputStickerSetEmpty())
            sent = False
            if vids:
                png = tmp + "/b.png"
                out = tmp + "/quote.webm"
                canvas.save(png)
                if await asyncio.to_thread(webm, png, vids, out):
                    await client.send_file(
                        ev.chat_id,
                        out,
                        reply_to=rep.id,
                        attributes=[types.DocumentAttributeVideo(duration=3, w=nw, h=nh), st],
                        force_document=False,
                    )
                    sent = True
            if not sent:
                out = tmp + "/quote.webp"
                canvas.save(out, "WEBP", quality=92)
                await client.send_file(ev.chat_id, out, reply_to=rep.id, attributes=[st], force_document=False)
            if progress:
                try:
                    await progress.delete()
                except Exception as exc:
                    logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
            try:
                await ev.delete()
            except Exception as exc:
                logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
        except Exception:
            traceback.print_exc()
            msg = "🌸 <b>ᴍɪᴋᴀꜱᴀ</b>\n<blockquote>❌ ᴄᴏᴜʟᴅɴ’ᴛ ᴄʀᴇᴀᴛᴇ ᴛʜᴇ sᴛɪᴄᴋᴇʀ. ᴛʀʏ ᴀɢᴀɪɴ ᴏʀ ᴜsᴇ ᴀ sᴍᴀʟʟᴇʀ ǫᴜᴏᴛᴇ.</blockquote>"
            try:
                if progress:
                    await progress.edit(msg, parse_mode="html")
                else:
                    await ev.reply(msg, parse_mode="html")
            except Exception as exc:
                logging.warning("Unexpected error in %s: %s", __name__, exc, exc_info=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def register(client_instance, allowed_callback):
    """Attach /q to Mikasa's existing MTProto client; does not add it to BotFather menu."""
    global client, _is_allowed
    client = client_instance
    _is_allowed = allowed_callback
    client.add_event_handler(quote, events.NewMessage(incoming=True, pattern=r"(?is)^/q(?:@\w+)?(?:\s+(.*))?$"))
