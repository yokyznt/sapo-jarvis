import colorsys
import json
import math
import pathlib

root = pathlib.Path(__file__).resolve().parent.parent
items = json.loads((root / "pc" / "accessories.json").read_text(encoding="utf-8-sig"))
out = root / "assets" / "accessories"
BODY, INK = "7fd86a", "15110f"
out.mkdir(parents=True, exist_ok=True)

R = 100.0
K = R * 1.04 / 108
BOX = "-135 -158 270 262"


def inside(x, y):
    if math.hypot(x + 51, y + 65) <= 43 or math.hypot(x - 51, y + 65) <= 43:
        return True
    rr = 74
    qx, qy = abs(x) - (108 - rr), abs(y) - (78 - rr)
    return math.hypot(max(qx, 0), max(qy, 0)) <= rr


def outline(n=180):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        dx, dy = math.cos(a), math.sin(a)
        u = 140.0
        while u > 0 and not inside(dx * u, dy * u):
            u -= 0.25
        pts.append((dx * u * K, dy * u * K))
    return pts


def hsv(hexc, sm, vm, add=0.0):
    r, g, b = (int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    r, g, b = colorsys.hsv_to_rgb(h, min(1, s * sm), min(1, v * vm + add))
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def star(cx, cy, r, fill, edge):
    pts = []
    for i in range(8):
        a = 2 * math.pi * i / 8 - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.32
        pts.append(f"{cx + math.cos(a) * rr:.1f} {cy + math.sin(a) * rr:.1f}")
    return f'<path d="M{" L".join(pts)}Z" fill="{fill}" stroke="{edge}" stroke-width="2" stroke-linejoin="round"/>'


def accessory(kind, a, d, pre):
    if kind == "leaf":
        tx, ty = R * 0.04, -R * 1.12
        pts = [(t / 20 * R * 0.8, -math.sin(t / 20 * math.pi) * R * 0.26) for t in range(21)]
        pts += [(t / 20 * R * 0.8, math.sin(t / 20 * math.pi) * R * 0.16) for t in range(19, 0, -1)]
        leaf = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z"
        return (f'<path d="M{R * 0.02:.1f} {-R * 0.84:.1f} L{tx:.1f} {ty:.1f}" stroke="{d}" stroke-width="3.5" stroke-linecap="round"/>'
                f'<g transform="translate({tx:.1f} {ty:.1f}) rotate(-28.6)"><path d="{leaf}" fill="{a}" stroke="{d}" stroke-width="2.5" stroke-linejoin="round"/>'
                f'<path d="M{R * 0.05:.1f} 0 L{R * 0.5:.1f} {-R * 0.02:.1f}" stroke="{d}" stroke-width="2.5" stroke-linecap="round"/></g>')
    if kind == "drop":
        cx, cy, r = R * 0.02, -R * 1.0, R * 0.17
        pts = [(cx + math.cos(t) * r, cy + math.sin(t) * r) for t in (math.pi * (-0.15 + 1.3 * i / 24) for i in range(25))]
        pts.append((cx, cy - r * 2.3))
        return (f'<path d="M{" L".join(f"{x:.1f} {y:.1f}" for x, y in pts)}Z" fill="{a}" stroke="{d}" stroke-width="2.5" stroke-linejoin="round"/>'
                f'<circle cx="{cx - r * 0.35:.1f}" cy="{cy - r * 0.2:.1f}" r="{r * 0.25:.1f}" fill="#fff"/>')
    if kind == "moon":
        cx, cy, r = R * 1.05, -R * 1.25, R * 0.2
        kx, ky, kr = cx + r * 0.5, cy - r * 0.3, r * 0.85
        return (f'<mask id="{pre}m"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r + 2:.1f}" fill="#fff"/><circle cx="{kx:.1f}" cy="{ky:.1f}" r="{kr:.1f}" fill="#000"/></mask>'
                f'<clipPath id="{pre}k"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}"/></clipPath>'
                f'<g mask="url(#{pre}m)"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{a}" stroke="{d}" stroke-width="2"/></g>'
                f'<circle cx="{kx:.1f}" cy="{ky:.1f}" r="{kr:.1f}" fill="none" stroke="{d}" stroke-width="2" clip-path="url(#{pre}k)"/>')
    if kind == "sparkle":
        return star(R * 1.1, -R * 1.1, R * 0.2, a, d) + star(-R * 1.15, -R * 0.75, R * 0.12, a, d)
    return ""


def poly(pts, fill, edge, w=4):
    return f'<path d="M{" L".join(f"{x:.1f} {y:.1f}" for x, y in pts)}Z" fill="{fill}" stroke="{edge}" stroke-width="{w}" stroke-linejoin="round"/>'


def back(kind, a, pre):
    ink = "#" + INK
    if kind == "gorro":
        c, s = math.cos(0.12), math.sin(0.12)
        t = lambda x, y: (R * 0.02 + x * c - y * s, -R * 0.8 + x * s + y * c)
        dots = "".join(f'<circle cx="{t((i - 1) * R * 0.09 * (1 - k), -R * 0.72 * k)[0]:.1f}" cy="{t((i - 1) * R * 0.09 * (1 - k), -R * 0.72 * k)[1]:.1f}" r="{R * 0.045:.1f}" fill="#fff"/>' for i, k in ((i, 0.25 + i * 0.22) for i in range(3)))
        (x0, y0), (x1, y1), (px, py) = t(-R * 0.34, 0), t(R * 0.34, 0), t(R * 0.02, -R * 0.74)
        return (poly([t(-R * 0.34, 0), t(R * 0.02, -R * 0.72), t(R * 0.34, 0)], a, ink) + dots
                + f'<path d="M{x0:.1f} {y0:.1f} L{x1:.1f} {y1:.1f}" stroke="#fff" stroke-width="{R * 0.08:.1f}" stroke-linecap="round"/>'
                + f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{R * 0.1:.1f}" fill="#fff" stroke="{ink}" stroke-width="3.2"/>')
    if kind == "corona":
        o = -R * 0.8
        pts = [(-R * 0.34, o), (-R * 0.38, o - R * 0.36), (-R * 0.17, o - R * 0.17), (0, o - R * 0.44), (R * 0.17, o - R * 0.17), (R * 0.38, o - R * 0.36), (R * 0.34, o)]
        tips = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{R * 0.045:.1f}" fill="{hsv(a[1:], 0.6, 1.2, 0.1)}"/>' for x, y in (pts[1], pts[3], pts[5]))
        gems = (f'<circle cx="0" cy="{o - R * 0.12:.1f}" r="{R * 0.06:.1f}" fill="#d71921"/>'
                f'<circle cx="{-R * 0.2:.1f}" cy="{o - R * 0.08:.1f}" r="{R * 0.035:.1f}" fill="#4fb3ff"/><circle cx="{R * 0.2:.1f}" cy="{o - R * 0.08:.1f}" r="{R * 0.035:.1f}" fill="#4fb3ff"/>')
        return poly(pts, a, hsv(a[1:], 1.1, 0.55)) + tips + gems
    if kind == "mono":
        kx, ky = R * 0.66, -R * 1.0
        d = hsv(a[1:], 1.1, 0.6)
        return (poly([(kx, ky), (kx - R * 0.3, ky - R * 0.17), (kx - R * 0.3, ky + R * 0.17)], a, d)
                + poly([(kx, ky), (kx + R * 0.3, ky - R * 0.17), (kx + R * 0.3, ky + R * 0.17)], a, d)
                + f'<circle cx="{kx:.1f}" cy="{ky:.1f}" r="{R * 0.08:.1f}" fill="{hsv(a[1:], 1, 0.9)}" stroke="{d}" stroke-width="4"/>')
    if kind == "audifonos":
        rx, ry, cy = R * 0.74 * 1.32, R * 0.74, -R * 0.42
        a0, a1 = math.pi * 1.06, math.pi * 1.94
        band = f'<path d="M{math.cos(a0) * rx:.1f} {cy + math.sin(a0) * ry:.1f} A{rx:.1f} {ry:.1f} 0 0 1 {math.cos(a1) * rx:.1f} {cy + math.sin(a1) * ry:.1f}" fill="none" stroke="#2b2b2b" stroke-width="{R * 0.08:.1f}" stroke-linecap="round"/>'
        cups = "".join(f'<ellipse cx="{s * R * 0.98:.1f}" cy="{cy:.1f}" rx="{R * 0.14:.1f}" ry="{R * 0.22:.1f}" fill="{a}" stroke="{ink}" stroke-width="4"/>'
                       f'<circle cx="{s * R * 0.95:.1f}" cy="{cy - R * 0.06:.1f}" r="{R * 0.04:.1f}" fill="#fff" opacity=".55"/>' for s in (-1, 1))
        return band + cups
    return accessory(kind, a, hsv(a[1:], 1.1, 0.7), pre)


def front(kind, a):
    if kind != "lentes":
        return ""
    rr, th, ey, ex = R * 0.27, R * 0.06, -57 * K, 50 * K
    out = ""
    for e in (-ex, ex):
        out += (f'<circle cx="{e:.1f}" cy="{ey:.1f}" r="{rr:.1f}" fill="#fff" fill-opacity=".14" stroke="{a}" stroke-width="{th:.1f}"/>'
                f'<path d="M{e - rr * 0.45:.1f} {ey - rr * 0.55:.1f} L{e - rr * 0.1:.1f} {ey - rr * 0.7:.1f}" stroke="#fff" stroke-opacity=".7" stroke-width="{th * 0.6:.1f}" stroke-linecap="round"/>')
    out += f'<path d="M{-ex + rr:.1f} {ey:.1f} L0 {ey - rr * 0.25:.1f} L{ex - rr:.1f} {ey:.1f}" fill="none" stroke="{a}" stroke-width="{th:.1f}" stroke-linejoin="round"/>'
    out += f'<path d="M{-ex - rr:.1f} {ey:.1f} L{-ex - rr * 1.9:.1f} {ey + rr * 0.15:.1f} M{ex + rr:.1f} {ey:.1f} L{ex + rr * 1.9:.1f} {ey + rr * 0.15:.1f}" stroke="{a}" stroke-width="{th:.1f}" stroke-linecap="round"/>'
    return out


def frog(s, pre):
    b, ink = BODY, "#" + INK
    top, bottom, rim = hsv(b, 0.85, 1.08), hsv(b, 1.15, 0.8), hsv(b, 1.25, 0.62)
    belly = hsv(b, 0.42, 1.1, 0.06)
    path = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in outline()) + "Z"
    u = K
    ew, eh = 39 * u, 57 * u
    eyes = ""
    for side in (-1, 1):
        ex, ey = side * 50 * u, -57 * u
        q = ew / 30
        eyes += (f'<rect x="{ex - ew / 2:.1f}" y="{ey - eh / 2:.1f}" width="{ew:.1f}" height="{eh:.1f}" rx="{ew / 2:.1f}" fill="{ink}"/>'
                 f'<circle cx="{ex + 4.5 * q:.1f}" cy="{ey - 10.5 * q:.1f}" r="{6.8 * q:.1f}" fill="#fff"/>'
                 f'<circle cx="{ex - 2 * q:.1f}" cy="{ey - 2.5 * q:.1f}" r="{2.2 * q:.1f}" fill="#fff" opacity=".8"/>'
                 f'<circle cx="{ex - 4.5 * q:.1f}" cy="{ey + eh * 0.22:.1f}" r="{2.6 * q:.1f}" fill="#fff" opacity=".45"/>')
    glints = (f'<ellipse cx="0" cy="0" rx="{R * 0.07:.1f}" ry="{R * 0.04:.1f}" fill="#fff" opacity=".55" transform="translate({R * 0.62:.1f} {-R * 0.6:.1f}) rotate(-34)"/>'
              f'<ellipse cx="0" cy="0" rx="{R * 0.06:.1f}" ry="{R * 0.032:.1f}" fill="#fff" opacity=".45" transform="translate({-R * 0.3:.1f} {-R * 0.92:.1f}) rotate(-20)"/>')
    acc = back(s["id"], "#" + s.get("accent", "ffffff"), pre)
    defs = (f'<linearGradient id="{pre}g" x1=".8" y1="0" x2=".2" y2="1"><stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient>'
            f'<radialGradient id="{pre}h" gradientUnits="userSpaceOnUse" cx="{R * 0.48:.1f}" cy="{-R * 0.47:.1f}" r="{R * 0.34:.1f}"><stop offset="0" stop-color="#fff" stop-opacity=".45"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
            f'<radialGradient id="{pre}r" gradientUnits="userSpaceOnUse" cx="0" cy="{-R * 0.1:.1f}" r="{R * 1.25:.1f}"><stop offset=".72" stop-color="{rim}" stop-opacity="0"/><stop offset="1" stop-color="{rim}" stop-opacity=".42"/></radialGradient>'
            f'<clipPath id="{pre}c"><path d="{path}"/></clipPath>')
    body = (f'<ellipse cx="0" cy="{88 * u:.1f}" rx="{R * 0.95:.1f}" ry="{R * 0.13:.1f}" fill="#000" opacity=".16"/>'
            f'<path d="{path}" fill="url(#{pre}g)"/>'
            f'<g clip-path="url(#{pre}c)"><ellipse cx="0" cy="{30 * u:.1f}" rx="{66 * u:.1f}" ry="{38 * u:.1f}" fill="{belly}"/><path d="{path}" fill="url(#{pre}r)"/><path d="{path}" fill="url(#{pre}h)"/></g>'
            f'<path d="{path}" fill="none" stroke="{rim}" stroke-width="2.5"/>{glints}{acc}{eyes}{front(s["id"], "#" + s.get("accent", "ffffff"))}')
    return defs, body


for old in out.glob("*.svg"):
    old.unlink()
for s in items:
    defs, body = frog(s, "")
    w, h = (float(v) for v in BOX.split()[2:])
    (out / f"{s['id']}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{BOX}" width="{w:.0f}" height="{h:.0f}"><defs>{defs}</defs>{body}</svg>\n', encoding="utf-8")
    print(s["id"])
