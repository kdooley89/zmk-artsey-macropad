# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10.1"]
# ///
"""
Render example GIFs of the OLED critter for the README.

This is a simulation, not a capture from the board. It draws the critter with
the same geometry and animation curves as
boards/shields/paintbrush_pad/status_screen.c, but plays fixed scripted
sequences instead of random ones. The status text only stands in for ZMK's
real widgets, which use LVGL fonts and icons.

    uv run tools/render_oled_gifs.py

Writes docs/oled-active.gif, docs/oled-wander.gif and docs/oled-nap.gif.
If you change the critter in status_screen.c, change it here too.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# ---- Must match status_screen.c ------------------------------------------

W, H = 128, 32
U = 2
MASCOT_W, MASCOT_H = 14 * U, 9 * U
MASCOT_MAX_X = W - MASCOT_W
MASCOT_Y = H - MASCOT_H
MASCOT_HOME_X = MASCOT_MAX_X
MASCOT_NAP_X = (W - MASCOT_W) // 2 - 8
TICK_MS = 100

HOP_CURVE = [-3, -5, -6, -5, -3, 0, 0, -3, -5, -6, -5, -3, 0]
KEY_HOP_CURVE = [-2, -3, -2, 0]
LEG_X = [3, 5, 8, 10]

# ---- Look of the GIFs ----------------------------------------------------

SCALE = 4
BEZEL = 10
LIT = (214, 232, 255)
DARK = (0, 0, 0)
BEZEL_COLOR = (24, 24, 27)

OUT_DIR = Path(__file__).resolve().parent.parent / "docs"


def font(size):
    return ImageFont.load_default(size=size)


STATUS_FONT = font(9)
Z_SMALL = font(8)
Z_BIG = font(10)


class Pose:
    def __init__(self, x=MASCOT_HOME_X, y_off=0, look=0, leg_phase=0, closed=False):
        self.x, self.y_off, self.look, self.leg_phase, self.closed = (
            x, y_off, look, leg_phase, closed)


def draw_critter(d, p):
    ox, oy = p.x, MASCOT_Y + p.y_off

    def rect(x, y, w, h, on=True):
        if w > 0 and h > 0:
            d.rectangle([ox + x, oy + y, ox + x + w - 1, oy + y + h - 1], fill=1 if on else 0)

    rect(2 * U, 0, 10 * U, 7 * U)        # body
    rect(0, 3 * U, 2 * U, 2 * U)         # left arm
    rect(12 * U, 3 * U, 2 * U, 2 * U)    # right arm
    for i in (0, 1):                     # eyes are holes in the body
        ex = (9 if i else 4) * U + p.look * U
        if p.closed:
            rect(ex - 1, 3 * U, U + 2, 1, on=False)
        else:
            rect(ex, 2 * U, U, 2 * U, on=False)
    for i, lx in enumerate(LEG_X):
        lifted = p.leg_phase != 0 and (i % 2) == (p.leg_phase - 1)
        rect(lx * U, 7 * U, U, U if lifted else 2 * U)


def frame(pose, status=False, nap_t=None):
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    if status:
        d.text((0, 0), "USB", font=STATUS_FONT, fill=1)
        d.text((W, 0), "87%", font=STATUS_FONT, fill=1, anchor="ra")
        d.text((0, H), "Claude", font=STATUS_FONT, fill=1, anchor="ld")
    draw_critter(d, pose)
    if nap_t is not None:
        phase = nap_t % 40
        d.text((pose.x + MASCOT_W + 2, 12 - phase // 6 + 3), "z", font=Z_SMALL, fill=1)
        if phase >= 20:
            d.text((pose.x + MASCOT_W + 9, 4 - (phase - 20) // 8 + 2), "Z", font=Z_BIG, fill=1)
    return img


def present(img):
    """1-bit 128x32 frame -> scaled RGB frame with a bezel."""
    rgb = Image.new("RGB", (W, H), DARK)
    rgb.paste(LIT, mask=img)
    rgb = rgb.resize((W * SCALE, H * SCALE), Image.NEAREST)
    out = Image.new("RGB", (W * SCALE + 2 * BEZEL, H * SCALE + 2 * BEZEL), BEZEL_COLOR)
    out.paste(rgb, (BEZEL, BEZEL))
    return out


def save(name, frames):
    OUT_DIR.mkdir(exist_ok=True)
    imgs = [present(f) for f in frames]
    path = OUT_DIR / name
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=TICK_MS,
                 loop=0, optimize=True, disposal=1)
    print(f"{path.relative_to(OUT_DIR.parent)}: {len(frames)} frames")


# ---- Scripted scenes -----------------------------------------------------

def active_scene():
    """Typing: status text, critter blinks, hops on key presses."""
    frames = []
    hops_at = {12, 22}
    hop_t = -1
    for t in range(36):
        if t in hops_at:
            hop_t = 0
        y = 0
        if hop_t >= 0:
            y = KEY_HOP_CURVE[hop_t]
            hop_t = hop_t + 1 if hop_t + 1 < len(KEY_HOP_CURVE) else -1
        frames.append(frame(Pose(y_off=y, closed=t in (5, 6, 30, 31)), status=True))
    return frames


def walk(pose, target, frames, blink_at=()):
    t = 0
    while pose.x != target:
        dist = target - pose.x
        step = min(abs(dist), 2)
        pose.look = 1 if dist > 0 else -1
        pose.x += step if dist > 0 else -step
        pose.leg_phase = (t % 2) + 1
        pose.y_off = -1 if t % 2 else 0
        pose.closed = t in blink_at
        frames.append(frame(pose))
        t += 1
    pose.leg_phase, pose.y_off, pose.look, pose.closed = 0, 0, 0, False


def wander_scene():
    """Idle: walk, look around, hop, walk home."""
    frames = []
    p = Pose()
    for t in range(6):
        frames.append(frame(p))
    walk(p, 18, frames, blink_at=(20, 21))
    for t in range(24):  # look left, centre, right, centre
        p.look = -1 if t < 8 else 0 if t < 12 else 1 if t < 20 else 0
        p.closed = t in (14, 15)
        frames.append(frame(p))
    p.look, p.closed = 0, False
    for y in HOP_CURVE:
        p.y_off = y
        frames.append(frame(p))
    p.y_off = 0
    for t in range(8):
        p.closed = t in (3, 4)
        frames.append(frame(p))
    p.closed = False
    walk(p, MASCOT_HOME_X, frames)
    return frames


def nap_scene():
    """After 2 idle minutes: eyes shut, breathing, floating Zs."""
    frames = []
    for t in range(120):  # 120 = LCM of breathing (24) and Z (40) cycles
        p = Pose(x=MASCOT_NAP_X, y_off=(t // 12) % 2, closed=True)
        frames.append(frame(p, nap_t=t))
    return frames


if __name__ == "__main__":
    save("oled-active.gif", active_scene())
    save("oled-wander.gif", wander_scene())
    save("oled-nap.gif", nap_scene())
