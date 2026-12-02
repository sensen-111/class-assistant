"""几何配图：按真实构型算坐标再作图（不是示意画）
输出 输出/figs/fig1.png fig2.png fig3.png
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from numpy import cos, pi, sin, sqrt

CAND = ["WenQuanYi Micro Hei", "Noto Sans CJK SC", "Microsoft YaHei", "SimHei"]
have = {f.name for f in font_manager.fontManager.ttflist}
FONT = next((c for c in CAND if c in have), None)
if FONT:
    plt.rcParams["font.sans-serif"] = [FONT]
plt.rcParams["axes.unicode_minus"] = False

NAVY, RED, GRAY = "#1F3864", "#C00000", "#777777"


def rot(v, deg):
    a = deg * pi / 180
    return np.array([v[0] * cos(a) - v[1] * sin(a), v[0] * sin(a) + v[1] * cos(a)])


def solve_config(PB, PC, ang=150, starts=600):
    """解出满足 PB/PC/∠APB 的等边三角形与内点 P 的真实坐标"""
    def res(x):
        s, px, py = x
        B = np.zeros(2)
        C = np.array([s, 0.0])
        A = rot(C, 60)
        P = np.array([px, py])
        v1, v2 = A - P, B - P
        c = np.dot(v1, v2) / np.linalg.norm(v1) / np.linalg.norm(v2)
        return np.array([np.linalg.norm(P - B) - PB,
                         np.linalg.norm(P - C) - PC,
                         c - cos(ang * pi / 180)])

    rng = np.random.default_rng(7)
    best = None
    for _ in range(starts):
        x = np.array([rng.uniform(1, 10), rng.uniform(0.1, 8), rng.uniform(0.1, 5)])
        for _ in range(80):
            r = res(x)
            if np.max(np.abs(r)) < 1e-11:
                break
            J = np.zeros((3, 3))
            h = 1e-7
            for j in range(3):
                xp = x.copy()
                xp[j] += h
                J[:, j] = (res(xp) - r) / h
            try:
                x = x + np.clip(np.linalg.solve(J, -r), -3, 3)
            except np.linalg.LinAlgError:
                break
        r = res(x)
        if np.max(np.abs(r)) < 1e-8:
            s, px, py = x
            B = np.zeros(2)
            C = np.array([s, 0.0])
            A = rot(C, 60)
            P = np.array([px, py])
            ok = py > 0 and py < s * sqrt(3) / 2
            if ok:
                pa = np.linalg.norm(P - A)
                if best is None:
                    best = dict(A=A, B=B, C=C, P=P, s=s, PA=pa)
    return best


def base_axes(ax, cfg, pad=0.6):
    pts = np.vstack([cfg["A"], cfg["B"], cfg["C"], cfg["P"]])
    lo, hi = pts.min(axis=0) - pad, pts.max(axis=0) + pad
    ax.set_xlim(lo[0], hi[0])
    ax.set_ylim(lo[1], hi[1])
    ax.set_aspect("equal")
    ax.axis("off")


def label(ax, pt, text, dx=0.0, dy=0.0, color="#000", size=13):
    ax.text(pt[0] + dx, pt[1] + dy, text, fontsize=size, color=color,
            ha="center", va="center", fontweight="bold")


def draw_triangle(ax, cfg):
    A, B, C = cfg["A"], cfg["B"], cfg["C"]
    tri = np.vstack([A, B, C, A])
    ax.plot(tri[:, 0], tri[:, 1], color=NAVY, lw=1.8)
    label(ax, A, "A", 0, 0.45)
    label(ax, B, "B", -0.45, -0.25)
    label(ax, C, "C", 0.45, -0.25)


os.makedirs("输出/figs", exist_ok=True)

# ---------- 图1：带旋转辅助线（题1，PB=3, PC=5） ----------
cfg = solve_config(3, 5)
A, B, C, P = cfg["A"], cfg["B"], cfg["C"], cfg["P"]
Pp = rot(P - B, 60) + B
fig, ax = plt.subplots(figsize=(4.4, 4.0), dpi=220)
draw_triangle(ax, cfg)
for X, Y, c, ls in [(P, A, RED, "-"), (P, B, RED, "-"), (P, C, RED, "-"),
                    (B, Pp, GRAY, "--"), (P, Pp, GRAY, "--"), (A, Pp, GRAY, "--")]:
    ax.plot([X[0], Y[0]], [X[1], Y[1]], color=c, ls=ls, lw=1.2)
ax.plot(*P, "o", color=RED, ms=5)
ax.plot(*Pp, "o", color=GRAY, ms=4)
label(ax, P, "P", -0.35, 0.3, RED)
label(ax, Pp, "P′", 0.35, 0.3, GRAY, 12)
base_axes(ax, dict(cfg, A=A, B=B, C=C, P=Pp))
fig.tight_layout()
fig.savefig("输出/figs/fig1.png")
plt.close(fig)

# ---------- 图2：无辅助线（题2，PB=2, PC=3） ----------
cfg2 = solve_config(2, 3)
A2, B2, C2, P2 = cfg2["A"], cfg2["B"], cfg2["C"], cfg2["P"]
fig, ax = plt.subplots(figsize=(4.4, 4.0), dpi=220)
draw_triangle(ax, cfg2)
for X, Y in [(P2, A2), (P2, B2), (P2, C2)]:
    ax.plot([X[0], Y[0]], [X[1], Y[1]], color=RED, lw=1.2)
ax.plot(*P2, "o", color=RED, ms=5)
label(ax, P2, "P", -0.35, 0.28, RED)
base_axes(ax, cfg2)
fig.tight_layout()
fig.savefig("输出/figs/fig2.png")
plt.close(fig)

# ---------- 图3：费马点（边长 2√3） ----------
s = 2 * sqrt(3)
B3 = np.zeros(2)
C3 = np.array([s, 0.0])
A3 = rot(C3, 60)
G = (A3 + B3 + C3) / 3
fig, ax = plt.subplots(figsize=(4.4, 4.0), dpi=220)
tri = np.vstack([A3, B3, C3, A3])
ax.plot(tri[:, 0], tri[:, 1], color=NAVY, lw=1.8)
for X in (A3, B3, C3):
    ax.plot([G[0], X[0]], [G[1], X[1]], color=RED, lw=1.2)
ax.plot(*G, "o", color=RED, ms=5)
label(ax, A3, "A", 0, 0.45)
label(ax, B3, "B", -0.45, -0.25)
label(ax, C3, "C", 0.45, -0.25)
label(ax, G, "P", -0.35, 0.3, RED)
ax.text((B3[0] + C3[0]) / 2, -0.75, "2√3", fontsize=12, color=NAVY, ha="center")
base_axes(ax, dict(cfg, A=A3, B=B3, C=C3, P=G))
fig.tight_layout()
fig.savefig("输出/figs/fig3.png")
plt.close(fig)

print("图已生成：fig1 fig2 fig3")
print(f"题1 构型：边长={cfg['s']:.4f} PA={cfg['PA']:.6f}（应为 4）")
print(f"题2 构型：边长={cfg2['s']:.4f} PA={cfg2['PA']:.6f}（应为 √5≈2.236068）")
