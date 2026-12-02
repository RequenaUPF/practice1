from PIL import Image, ImageDraw, ImageFont
W, H = 1280, 720
BG, PANEL, LINE, TXT, MUTED = "#0f1115", "#171a21", "#272b35", "#e8eaf0", "#9aa1b2"
PINK, YEL, GREEN, BLUE, RED = "#ff5d8f", "#ffc857", "#3ecf8e", "#4c78a8", "#ff6b6b"
FD = "/usr/share/fonts/opentype/inter/"
def f(size, w="Bold"): return ImageFont.truetype(FD + "Inter-%s.otf" % w, size)
def mono(size): return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", size)
def base(kicker=None):
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    if kicker:
        d.text((80, 64), kicker.upper(), font=f(22, "SemiBold"), fill=PINK)
    d.text((W - 80, H - 50), "THE MONSTER API · P2", font=f(16, "SemiBold"), fill=LINE, anchor="rs")
    return im, d
def save(im, name): im.save("cards/%s.png" % name)

# 1 title
im, d = base()
d.text((80, 230), "The", font=f(64), fill=TXT)
d.text((80, 300), "Monster", font=f(120), fill=PINK)
d.text((80, 430), "API", font=f(120), fill=TXT)
d.text((80, 580), "Codec Wars · transcoding · adaptive streaming · AI agents", font=f(28, "Medium"), fill=MUTED)
d.rectangle((W - 330, 230, W - 80, 560), outline=PINK, width=4)
for i, (h, c) in enumerate([(1080, TXT), (720, YEL), (480, MUTED), (360, LINE)]):
    d.text((W - 205, 270 + i * 70), "%dp" % h, font=f(44), fill=c, anchor="mt")
save(im, "01_title")

# 2 timeline
im, d = base("Sistemes de Codificació d'Àudio i Vídeo · UPF 2026")
d.text((80, 110), "One repo, four labs", font=f(64), fill=TXT)
steps = [("S1", "Build your own JPEG", "DCT, quantisation\nzig-zag, RLE"),
         ("P1", "JPEG as a Service", "FastAPI\n2 Docker containers"),
         ("S2", "MPEG-4 lab", "GOP, motion vectors\n4-track MP4"),
         ("P2", "Codec Wars", "VP8 · VP9 · H.265 · AV1\nladder · HLS · GUI")]
x0 = 80
for i, (k, t, s) in enumerate(steps):
    x = x0 + i * 290; on = k == "P2"
    d.rounded_rectangle((x, 300, x + 260, 560), 18, fill=PINK if on else PANEL, outline=LINE, width=2)
    col = "#111" if on else TXT
    d.text((x + 24, 324), k, font=f(64), fill=col)
    d.text((x + 24, 420), t, font=f(21), fill=col)
    for j, part in enumerate(s.split("\n")):
        d.text((x + 24, 462 + j * 26), part, font=f(16, "Medium"), fill="#222" if on else MUTED)
    if i < 3: d.text((x + 272, 430), "›", font=f(40), fill=MUTED, anchor="mm")
d.text((80, 610), "Built by an AI coding agent. Checked, measured and judged by a human.", font=f(26, "Medium"), fill=MUTED)
save(im, "02_timeline")

def chapter(n, title, sub, name):
    im, d = base()
    d.text((80, 230), "%02d" % n, font=f(150), fill=PINK)
    d.text((80, 420), title, font=f(76), fill=TXT)
    d.text((80, 520), sub, font=f(30, "Medium"), fill=MUTED)
    save(im, name)
chapter(1, "Pick a video. Pick a codec.", "Upload or choose from the server · VP8 · VP9 · H.265 · AV1 · live progress", "03_ch1")
chapter(2, "Codec Wars", "Big Buck Bunny · 20 s · 1080p · same target bitrate for everyone", "05_ch2")
chapter(3, "One video, four qualities", "Encoding ladder → HLS → the player switches on the fly", "09_ch3")
chapter(4, "Who built this?", "Issue → AI agent → pull request → second AI → human decision", "11_ch4")

# chart card
im, d = base("Codec Wars · 4 codecs × 4 bitrates · PSNR-Y")
ch = Image.open("/home/claude/p2/evidence/p2/ex3/codec_wars.png")
ch = ch.resize((1120, int(1120 * ch.height / ch.width)))
im.paste(ch, (80, 140))
d.text((80, 140 + ch.height + 30), "Same machine (2 CPUs), nothing else running · real bitrate on the x axis: encoders overshoot their target",
       font=f(20, "Medium"), fill=MUTED)
save(im, "07_chart")

# numbers card
im, d = base("Codec Wars · target 2 Mbps")
d.text((80, 110), "Quality, size and time", font=f(56), fill=TXT)
rows = [("VP8", "2082", "36.0", "48.8", "#e45756"), ("VP9", "2373", "40.6", "71.2", "#f58518"),
        ("H.265", "2636", "40.1", "42.9", "#4c78a8"), ("AV1", "2045", "41.1", "48.8", "#54a24b")]
hdr = ["Codec", "Real kbps", "PSNR-Y (dB)", "Encode (s)"]
xs = [80, 380, 640, 920]
for x, h in zip(xs, hdr): d.text((x, 230), h, font=f(24, "SemiBold"), fill=MUTED)
for i, (c, k, p, t, col) in enumerate(rows):
    y = 290 + i * 80
    d.line((80, y - 14, 1200, y - 14), fill=LINE, width=2)
    d.rounded_rectangle((80, y + 6, 96, y + 40), 4, fill=col)
    for x, v in zip(xs, [c, k, p, t]):
        d.text((x + (30 if x == 80 else 0), y), v, font=f(40), fill=TXT)
d.text((80, 630), "VMAF: pending (needs ffmpeg with libvmaf, see ffmpeg/Dockerfile)", font=f(20, "Medium"), fill=MUTED)
save(im, "08_numbers")

# ladder card
im, d = base("Encoding ladder · H.264 · fixed 4 s GOP")
d.text((80, 110), "The ladder", font=f(56), fill=TXT)
lad = [("1080p", "4500k", "5308", "42.1"), ("720p", "2500k", "3053", "36.2"), ("480p", "1200k", "1584", "32.7"), ("360p", "700k", "918", "30.9")]
for i, (r, t, k, p) in enumerate(lad):
    y = 230 + i * 95; w = int(1000 * int(k) / 5308)
    w = int(520 * int(k) / 5308)
    d.rounded_rectangle((200, y, 200 + w, y + 64), 10, fill=[PINK, YEL, BLUE, "#5b6274"][i])
    d.text((80, y + 12), r, font=f(34), fill=TXT)
    d.text((200 + w + 20, y + 16), "target %s · real %s kbps · %s dB" % (t, k, p), font=f(24, "SemiBold"), fill=TXT)
d.text((80, 630), "Keyframes aligned in every rung → the player can switch at any segment boundary", font=f(22, "Medium"), fill=MUTED)
save(im, "10_ladder")

# pipeline card
im, d = base("Ex 7 · the AI pipeline")
d.text((80, 110), "Who decides?", font=f(56), fill=TXT)
boxes = [("GitHub issue", "written by Marc", TXT), ("AI agent", "Claude Code builds it", PINK), ("Pull request", "branch ai/issue-1-dash", TXT),
         ("Second AI", "Gemini reviews", YEL), ("Human", "merge or not", GREEN)]
for i, (t, s, c) in enumerate(boxes):
    x = 80 + i * 228
    d.rounded_rectangle((x, 300, x + 200, 470), 16, fill=PANEL, outline=c, width=3)
    d.text((x + 100, 350), t, font=f(26), fill=c, anchor="mt")
    d.text((x + 100, 400), s, font=f(16, "Medium"), fill=MUTED, anchor="mt")
    if i < 4: d.text((x + 214, 385), "›", font=f(36), fill=MUTED, anchor="mm")
d.text((80, 560), "First real feature delivered this way: POST /video/dash (MPEG-DASH output)", font=f(26, "Medium"), fill=TXT)
save(im, "12_pipeline")

# bug card
im, d = base("AI_EVALUATION.md · F1")
d.text((80, 110), "The bug that almost won the war", font=f(52), fill=TXT)
def left(path):
    c = Image.open(path); c = c.crop((0, 0, c.width // 3, c.height)); return c.resize((380, int(380 * c.height / c.width)))
a = left("/home/claude/p2/evidence/p2/ex9/codec_wars_run1_BUGGY.png"); b = left("/home/claude/p2/evidence/p2/ex3/codec_wars.png")
im.paste(a, (80, 220)); im.paste(b, (620, 220))
d.text((80, 200), "Run 2: H.265 & AV1 stuck at ~31 dB", font=f(22, "SemiBold"), fill=RED, anchor="ls")
d.text((620, 200), "Run 3: frames paired by number, not timestamp", font=f(22, "SemiBold"), fill=GREEN, anchor="ls")
d.text((80, 230 + a.height + 20), "The agent made a clean table and a nice chart from a broken metric.", font=f(24, "Medium"), fill=TXT)
d.text((80, 230 + a.height + 60), "Caught only because quality did not rise with bitrate. Lesson: check the numbers, not just the code.", font=f(20, "Medium"), fill=MUTED)
save(im, "13_bug")

# numbers of the project
im, d = base("Under the hood")
d.text((80, 110), "By the numbers", font=f(56), fill=TXT)
stats = [("147", "tests passing"), ("95 %", "coverage"), ("20+", "commits in P2"), ("3", "Codec Wars runs"), ("8", "agent failures logged"), ("-7 %", "complexity after refactor")]
for i, (n, l) in enumerate(stats):
    x = 80 + (i % 3) * 380; y = 230 + (i // 3) * 190
    d.text((x, y), n, font=f(84), fill=[PINK, YEL, TXT][i % 3])
    d.text((x, y + 100), l, font=f(24, "Medium"), fill=MUTED)
save(im, "14_stats")

# outro
im, d = base()
d.text((80, 250), "Upload. Encode.", font=f(80), fill=TXT)
d.text((80, 350), "Stream. Measure.", font=f(80), fill=PINK)
d.text((80, 470), "github.com/RequenaUPF/practice1", font=mono(30), fill=YEL)
d.text((80, 530), "Marc Requena · Sistemes de Codificació d'Àudio i Vídeo · UPF", font=f(24, "Medium"), fill=MUTED)
save(im, "15_outro")

# caption bars for recordings
def bar(text, name):
    im = Image.new("RGBA", (W, 70), (15, 17, 21, 215)); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 8, 70), fill=PINK); d.text((32, 35), text, font=f(26, "SemiBold"), fill=TXT, anchor="lm")
    im.save("cards/bar_%s.png" % name)
bar("Pick a server video · choose AV1 at 1 Mbps · the job reports its progress", "conv")
bar("The result plays straight in the browser", "res")
bar("Ladder → HLS: four renditions encoded, then packaged", "hls")
bar("Force 360p, then 1080p, then back to Auto: the badge shows the switch", "switch")
bar("Same 500 kbps target · 100 % crop · labels show the REAL bitrate", "grid")
