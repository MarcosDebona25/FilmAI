"""Dibuja los diagramas de la entrega a partir de las definiciones de docs/.

Uso, desde esta carpeta:
    uv run --no-project --with pillow --with matplotlib python generar.py

Los atributos, los métodos y los casos de uso salen de los archivos 03_Diagrama*.
Las posiciones, las relaciones y las cardinalidades están escritas acá: si
cambian en la definición, hay que actualizarlas a mano.
"""

import json
import math
import os
from pathlib import Path

import matplotlib
from PIL import Image, ImageDraw, ImageFont

AQUI = Path(__file__).resolve().parent
DOCS = AQUI.parents[1]
F = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data/fonts/ttf/")
S = 2


def fo(n, b=False):
    return ImageFont.truetype(
        F + ("DejaVuSans-Bold.ttf" if b else "DejaVuSans.ttf"), n * S
    )


f = fo(17)
fb = fo(18, 1)
fl = fo(16, 1)
D = {
    p["id"]: {c["id"]: c for c in p["cells"]}
    for p in json.load(open(DOCS / "03_DiagramaClases_DiagramaTablas.json"))["pages"]
}


class C:
    def __init__(s, w, h):
        s.im = Image.new("RGB", (w * S, h * S), "white")
        s.d = ImageDraw.Draw(s.im)
        s.b = {}

    def line(s, pts, dash=False, w=2):
        for (a, b), (c, d) in zip(pts, pts[1:]):
            if not dash:
                s.d.line([a * S, b * S, c * S, d * S], fill="black", width=w * S // 1)
                continue
            L = math.hypot(c - a, d - b)
            n = int(L // 12) or 1
            for i in range(n):
                t, u = i / n, (i + 0.6) / n
                s.d.line(
                    [
                        (a + (c - a) * t) * S,
                        (b + (d - b) * t) * S,
                        (a + (c - a) * u) * S,
                        (b + (d - b) * u) * S,
                    ],
                    fill="black",
                    width=w * S,
                )

    def txt(s, x, y, t, font=fl, an="mm", bg=True):
        bb = s.d.textbbox((x * S, y * S), t, font=font, anchor=an)
        if bg:
            s.d.rectangle([bb[0] - 4, bb[1] - 3, bb[2] + 4, bb[3] + 3], fill="white")
        s.d.text((x * S, y * S), t, font=font, fill="black", anchor=an)

    def box(s, id, lab, x, y, w, sep=None):
        ls = lab.split("\n")
        enum = ls[0].startswith("<<")
        tl = ls[:2] if enum else ls[:1]
        bd = ls[len(tl) :]
        lh = 24
        th = 30 * len(tl) + 8 if not enum else 58
        h = th + lh * len(bd) + 14
        parts = [bd]
        if sep == "uml" and not enum:
            m = [l for l in bd if "(" in l.split(":")[0]]
            a = [l for l in bd if l not in m]
            parts = [a, m]
            h += 12
        s.d.rectangle(
            [x * S, y * S, (x + w) * S, (y + h) * S],
            outline="black",
            width=2 * S,
            fill="white",
        )
        s.d.rectangle(
            [x * S, y * S, (x + w) * S, (y + th) * S],
            outline="black",
            width=2 * S,
            fill="#D9D9D9",
        )
        for i, t in enumerate(tl):
            s.txt(
                x + w / 2,
                y + (th / len(tl)) * (i + 0.5),
                t,
                fb if i == len(tl) - 1 else f,
                bg=False,
            )
        yy = y + th + 8
        for k, p in enumerate(parts):
            if k:
                s.line([(x, yy + 4), (x + w, yy + 4)])
                yy += 12
            for l in p:
                l = l.rstrip()
                assert s.d.textlength(l, font=f) / S <= w - 16, (
                    id,
                    l,
                    s.d.textlength(l, font=f) / S,
                )
                s.d.text(((x + 9) * S, yy * S), l, font=f, fill="black")
                yy += lh
        s.b[id] = (x, y, x + w, y + h)
        return y + h

    def dia(s, x, y, dx, dy):
        a = 11
        l = 15
        p = [
            (x, y),
            (x + dx * l + dy * a * 0.7, y + dy * l + dx * a * 0.7),
            (x + dx * 2 * l, y + dy * 2 * l),
            (x + dx * l - dy * a * 0.7, y + dy * l - dx * a * 0.7),
        ]
        s.d.polygon([(u * S, v * S) for u, v in p], fill="black")

    def arrow(s, p, q, dash=True):
        s.line([p, q], dash)
        a = math.atan2(q[1] - p[1], q[0] - p[0])
        for k in (0.45, -0.45):
            s.line([q, (q[0] - 14 * math.cos(a + k), q[1] - 14 * math.sin(a + k))])


# ---- clases
P = D["page-clases"]
L = lambda i: P[i]["label"]
c = C(1660, 1900)
B = lambda i, x, y, w: c.box(i, L(i), x, y, w, "uml")
B("cls-usuario", 20, 20, 420)
B("cls-resena", 610, 20, 360)
B("cls-calificacion", 610, 320, 360)
B("cls-lista", 610, 680, 360)
B("cls-produccion", 1120, 70, 480)
B("cls-chat", 20, 1010, 480)
B("cls-mensaje", 650, 1180, 320)
B("cls-embedding", 1120, 860, 480)
B("cls-traduccion", 1120, 1230, 480)
x = 20
for i, w in (
    ("enum-estado", 270),
    ("enum-tipogenero", 240),
    ("enum-tipolista", 240),
    ("enum-tipoautor", 240),
    ("enum-tipoproduccion", 250),
    ("enum-estado-embedding", 270),
):
    B(i, x, 1460, w)
    x += w + 20
b = c.b


def hor(a, z, y, la, lz, da=0, dz=0):
    x1, x2 = b[a][2], b[z][0]
    assert b[a][1] < y < b[a][3] and b[z][1] < y < b[z][3], (a, z, y)
    c.line([(x1, y), (x2, y)])
    if da:
        c.dia(x1, y, 1, 0)
    if dz:
        c.dia(x2, y, -1, 0)
    c.txt(x1 + (34 if not da else 54), y - 16, la)
    c.txt(x2 - (34 if not dz else 54), y - 16, lz)


def ver(a, z, x, la, lz, da=0, dz=0):
    y1, y2 = b[a][3], b[z][1]
    c.line([(x, y1), (x, y2)])
    if da:
        c.dia(x, y1, 0, 1)
    if dz:
        c.dia(x, y2, 0, -1)
    c.txt(x + 32, y1 + 16, la)
    c.txt(x + 32, y2 - 16, lz)


hor("cls-usuario", "cls-calificacion", 440, "1..1", "0..*")
hor("cls-usuario", "cls-lista", 780, "1..1", "4..*")
ver("cls-resena", "cls-calificacion", 790, "0..1", "1..1", 0, 1)
hor("cls-calificacion", "cls-produccion", 440, "0..*", "1..1")
hor("cls-lista", "cls-produccion", 720, "0..*", "0..*")
ver("cls-usuario", "cls-chat", 230, "1..1", "1..*")
hor("cls-chat", "cls-mensaje", 1260, "1..1", "0..*", 1, 0)
ver("cls-produccion", "cls-embedding", 1360, "1..1", "0..1", 1, 0)


def der(a, z, la, lz, d):
    X = b[a][2]
    y1 = b[a][3] - 50
    y2 = (b[z][1] + b[z][3]) / 2
    c.line([(X, y1), (X + 40, y1), (X + 40, y2), (X, y2)])
    if d:
        c.dia(X, y1, 1, 0)
    c.txt(X + 26, y1 - 22, la)
    c.txt(X + 24, y2 + 18, lz)


der("cls-produccion", "cls-traduccion", "1..1", "0..*", 1)
c.im.crop((0, 0, 1660 * S, (max(v[3] for v in b.values()) + 20) * S)).save(
    AQUI / "clases.png"
)
# ---- tablas
P = D["page-tablas"]
c = C(1960, 1700)
# líneas largas partidas para que entren
import textwrap


def T(i, x, y, w):
    out = []
    for l in L(i).split("\n"):
        if c.d.textlength(l, font=f) / S <= w - 16:
            out.append(l)
        else:
            r = textwrap.wrap(l.strip(), int((w - 70) / 10.2))
            pre = (
                l[:4]
                if l[:2] in ("PK", "FK")
                else ("    " if l.startswith("    ") else "")
            )
            r = textwrap.wrap(l[len(pre) :].strip(), int((w - 70) / 10.2))
            out += [pre + r[0]] + ["          " + q for q in r[1:]]
    c.box(i, "\n".join(out), x, y, w)


T("tbl-usuario", 60, 20, 470)
T("tbl-lista", 60, 680, 470)
T("tbl-chat", 60, 1120, 470)
T("tbl-resena", 730, 20, 430)
T("tbl-calificacion", 730, 310, 430)
T("tbl-tiene", 730, 680, 430)
T("tbl-mensaje", 730, 1120, 430)
T("tbl-produccion", 1360, 120, 500)
T("tbl-embedding", 1360, 860, 500)
T("tbl-traduccion", 1360, 1300, 500)
b = c.b
hor("tbl-usuario", "tbl-calificacion", 420, "1", "N")
ver("tbl-usuario", "tbl-lista", 290, "1", "N")
ver("tbl-resena", "tbl-calificacion", 945, "1", "1")
hor("tbl-calificacion", "tbl-produccion", 420, "N", "1")
hor("tbl-lista", "tbl-tiene", 760, "1", "N")
p = b["tbl-produccion"]
t = b["tbl-tiene"]
if p[3] > 705:
    hor("tbl-tiene", "tbl-produccion", (680 + p[3]) / 2, "N", "1")
else:
    c.line([(t[2], 760), (1500, 760), (1500, p[3])])
    c.txt(t[2] + 26, 744, "N")
    c.txt(1520, p[3] + 16, "1")
ver("tbl-produccion", "tbl-embedding", 1620, "1", "1")
der("tbl-produccion", "tbl-traduccion", "1", "N", 0)
hor("tbl-chat", "tbl-mensaje", 1200, "1", "N")
u = b["tbl-usuario"]
h = b["tbl-chat"]
c.line([(60, 300), (25, 300), (25, 1200), (60, 1200)])
c.txt(44, 284, "1")
c.txt(44, 1184, "N")
c.im.crop((0, 0, 1960 * S, (max(v[3] for v in b.values()) + 20) * S)).save(
    AQUI / "tablas.png"
)
# ---- casos de uso
import re

N = dict(
    re.findall(
        r'usecase "(CU-\d+: [^"]+)" as (CU\d+)', open(DOCS / "03_DiagramaCU.md").read()
    )
)
N = {v: k for k, v in N.items()}
assert len(N) == 21
c = C(1760, 1760)
c.d.rectangle([300 * S, 20 * S, 1500 * S, 1735 * S], outline="black", width=2 * S)
c.txt(900, 45, "Sistema", fb)
W, H = 430, 74
pos = {}


def cu(i, x, y):
    pos[i] = (x, y)
    c.d.ellipse(
        [(x - W / 2) * S, (y - H / 2) * S, (x + W / 2) * S, (y + H / 2) * S],
        outline="black",
        width=2 * S,
        fill="#F2F2F2",
    )
    ls = textwrap.wrap(N[i], 33)
    for k, l in enumerate(ls):
        c.txt(x, y + (k - (len(ls) - 1) / 2) * 22, l, f, bg=False)


A = "CU001 CU003 CU004 CU020 CU007 CU005 CU010 CU008 CU011 CU009 CU012 CU015 CU013 CU016 CU017".split()
for k, i in enumerate(A):
    cu(i, 600, 105 + k * 112)


def R(k):
    return 105 + k * 112


for i, k in (
    ("CU002", 0),
    ("CU006", 5),
    ("CU019", 7),
    ("CU021", 9),
    ("CU014", 11),
    ("CU018", 13),
):
    cu(i, 1230, R(k))


def act(x, y, t):
    c.d.ellipse(
        [(x - 16) * S, (y - 50) * S, (x + 16) * S, (y - 18) * S],
        outline="black",
        width=2 * S,
    )
    for a in (
        [(x, y - 18), (x, y + 20)],
        [(x - 26, y - 4), (x + 26, y - 4)],
        [(x, y + 20), (x - 20, y + 48)],
        [(x, y + 20), (x + 20, y + 48)],
    ):
        c.line(a)
    for k, l in enumerate(t.split("\n")):
        c.txt(x, y + 66 + k * 22, l, fl)


act(110, R(0.5), "Google")
act(110, R(6.5), "Usuario")
act(110, R(13.5), "Administrador")
act(1620, R(7), "API TMDB")
act(1620, R(9), "Sistema\n(tarea programada)")
act(1620, R(13), "API LLM\nde Chatbot")


def asoc(x, y, i, side=-1):
    c.line([(x, y), (pos[i][0] + side * W / 2, pos[i][1])])


for i in ("CU001", "CU003"):
    asoc(140, R(0.5), i)
for i in A[:13]:
    if i in (
        "CU001",
        "CU003",
        "CU004",
        "CU005",
        "CU007",
        "CU008",
        "CU009",
        "CU010",
        "CU011",
        "CU012",
        "CU013",
        "CU015",
        "CU020",
    ):
        asoc(140, R(6.5), i)
for i in ("CU016", "CU017"):
    asoc(140, R(13.5), i)
for i, k in (("CU019", 7), ("CU021", 9), ("CU018", 13)):
    asoc(1590, R(k), i, 1)


def rel(a, z, t):
    (x1, y1), (x2, y2) = pos[a], pos[z]
    if x1 == x2:
        s = 1 if y2 > y1 else -1
        p, q = (x1, y1 + s * H / 2), (x2, y2 - s * H / 2)
    else:
        s = 1 if x2 > x1 else -1
        p, q = (x1 + s * W / 2, y1), (x2 - s * W / 2, y2)
    c.arrow(p, q)
    mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    c.txt(mx + (70 if x1 == x2 else 0), my - (0 if x1 == x2 else 16), t, fo(14))


for a, z in (
    ("CU001", "CU002"),
    ("CU013", "CU018"),
    ("CU008", "CU019"),
    ("CU010", "CU008"),
    ("CU021", "CU019"),
):
    rel(a, z, "«include»")
for a, z in (
    ("CU006", "CU005"),
    ("CU014", "CU013"),
    ("CU011", "CU008"),
    ("CU012", "CU009"),
):
    rel(a, z, "«extend»")
c.im.save(AQUI / "cu.png")
