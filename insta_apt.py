"""인스타그램 캐러셀(1080×1350) — 오늘의 한 단지 (국토부 실거래가).

python insta_apt.py apt_data/jayeon_hillstate.json --out insta_apt_out
"""
from __future__ import annotations

import os

import argparse
import json
import math
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Circle, Ellipse, FancyBboxPatch, Rectangle, Wedge

from card_font import wrap  # 한글 글꼴 등록도 함께

# ───────── 카드 색상 ─────────
BG = "#F2F8F9"      # 바탕: 아주 옅은 아쿠아
CARD = "#FFFFFF"    # 상자
EDGE = "#D3E6EA"    # 상자 테두리·구분선
INK = "#0F2A33"     # 본문
SUB = "#5B7D86"     # 보조 글
DEEP = "#174D5C"    # 대표색 (딥 틸)
NAVY = "#0F3A47"    # 로고 반원
AQUA = "#2FA6BA"    # 강조 아쿠아
MINT = "#BFE0E6"    # 기본 막대
SOFT = "#E4F3F6"    # 해설 상자
HI = "#E8604C"      # 이 단지 (코랄)
UP, DOWN = "#E5484D", "#2E6FB8"
GRID = "#DCEBEE"
# 카드 크기: 기본 1080×1350(캐러셀). 릴스용 세로 카드는 APT_CARD_PX_H(예: 1540)로 높이를 늘리고,
# APT_FS로 글자·선 굵기를 함께 키운다(픽셀 크기는 그대로).
_PX_H = float(os.environ.get("APT_CARD_PX_H") or 1350)
_FS = float(os.environ.get("APT_FS") or 1)
DPI, W, H = 100 * _FS, 10.8 / _FS, _PX_H / 100 / _FS
# 게시 계정 표기는 저장소 Secrets(APT_HANDLE·APT_BRAND_WORD)로 받는다 — 코드에는 적지 않음
# APT_BRAND: aptlab이면 막대 심볼, 그 밖에는 반원·사각 심볼
BRAND = os.environ.get("APT_BRAND", "").strip().lower()
HANDLE = os.environ.get("APT_HANDLE", "")
BRAND_WORD = os.environ.get("APT_BRAND_WORD", "")
FOOTER = "출처: 국토교통부 등 공공데이터 · 정보 제공용 · 투자 권유 아님"

_have = {f.name for f in matplotlib.font_manager.fontManager.ttflist}
plt.rcParams["font.family"] = [f for f in ("Space Grotesk", "Noto Sans CJK KR", "NanumGothic", "Noto Sans KR")
                               if f in _have] or ["sans-serif"]
plt.rcParams["axes.unicode_minus"] = False

TOTAL = 6
_PAGE = [0]


def eok(man: float, d: int = 1) -> str:
    """만원 → '21.4억'"""
    return f"{man / 10000:.{d}f}억"


def short(name, n=11):
    return name if len(name) <= n else name[:n - 1] + "…"


def px(pt):
    """글자 크기(pt) → 그림 높이 비율 (줄 간격 계산용)"""
    return pt * DPI / 72 / (H * DPI)


def symbol(fig, x, y, s=0.026):
    """심볼 — 기본: 반원 + 반사각 / aptlab: 키가 커지는 막대 세 개"""
    ax = fig.add_axes([x, y - s * W / H / 2 * 1.0, s, s * W / H])
    ax.set_xlim(-1, 1)
    ax.set_ylim(-1, 1)
    ax.set_aspect("equal")
    ax.axis("off")
    if BRAND != "aptlab":
        ax.add_patch(Wedge((0, 0), 1, 90, 270, color=NAVY, lw=0))
        ax.add_patch(Rectangle((0, -1), 1, 2, color=AQUA, lw=0))
        return
    for i, (h, c) in enumerate(((0.9, AQUA), (1.4, NAVY), (2.0, "#F4B43C"))):
        ax.add_patch(Rectangle((-1 + i * 0.7, -1), 0.55, h, color=c, lw=0))


def canvas(_i, kicker):
    """장 번호는 실제로 만든 순서대로 매긴다 (데이터 없는 카드는 빠짐)"""
    _PAGE[0] += 1
    fig = plt.figure(figsize=(W, H), dpi=DPI, facecolor=BG)
    T = lambda *a, **k: fig.text(*a, parse_math=False, **k)
    symbol(fig, 0.07, 0.957)
    T(0.105, 0.957, kicker, fontsize=15.5, color=DEEP, weight="bold", va="center")
    T(0.93, 0.957, f"{_PAGE[0]:02d} / {TOTAL:02d}", fontsize=14, color=SUB, ha="right", va="center")
    fig.add_artist(plt.Line2D([0.07, 0.93], [0.937, 0.937], color=EDGE, lw=1.4, transform=fig.transFigure))
    fig.add_artist(plt.Line2D([0.07, 0.93], [0.058, 0.058], color=EDGE, lw=1.0, transform=fig.transFigure))
    T(0.07, 0.035, BRAND_WORD, fontsize=11, color=DEEP, weight="bold", va="center")
    T(0.255, 0.035, FOOTER, fontsize=11, color=SUB, va="center")
    T(0.93, 0.035, HANDLE, fontsize=12.5, color=DEEP, ha="right", weight="bold", va="center")
    return fig, T


def box(fig, x, y, w, h, fc=CARD, ec=EDGE, lw=1.3, r=0.016):
    fig.add_artist(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                  transform=fig.transFigure, fc=fc, ec=ec, lw=lw, zorder=-5))


def headline(T, big, sub, size=46):
    T(0.07, 0.868, big, fontsize=size, weight="bold", color=INK, va="center")
    T(0.07, 0.815, sub, fontsize=16.5, color=SUB, va="center")


def tip(fig, T, y, text, label="읽는 법", width=32):
    """해설 한 줄 상자 — 글 묶음을 상자 세로 가운데에 맞춘다 (아래 끝 y)"""
    lines = wrap(text, width, 4)
    lh, pad = 0.031, 0.026
    h = pad * 2 + lh * len(lines)
    box(fig, 0.07, y, 0.86, h, fc=SOFT, ec=SOFT)
    fig.add_artist(Rectangle((0.07, y + 0.012), 0.006, h - 0.024, transform=fig.transFigure, color=AQUA, lw=0))
    yc = y + h / 2
    T(0.1, yc, label, fontsize=16, weight="bold", color=DEEP, va="center")
    for i, ln in enumerate(lines):
        T(0.215, yc + (len(lines) - 1) / 2 * lh - i * lh, ln, fontsize=17.5, color=INK, va="center")
    return h


def _why_rows(title, items, width):
    rows = [("t", title, 0.046)]
    for head, body in items:
        rows.append(("h", head, 0.04))
        rows += [("b", ln, 0.031) for ln in wrap(body, width, 4)]
    return rows


def why_height(title, items, width=31):
    return 0.044 + sum(r[2] for r in _why_rows(title, items, width))


def why(fig, T, y, title, items, width=31):
    """'왜 그럴까?' 해설 상자 — 줄마다 칸 가운데에 글을 놓아 위아래 여백이 같다 (아래 끝 y)"""
    rows = _why_rows(title, items, width)
    h = why_height(title, items, width)
    box(fig, 0.07, y, 0.86, h, fc=SOFT, ec=SOFT)
    fig.add_artist(Rectangle((0.07, y + 0.014), 0.006, h - 0.028, transform=fig.transFigure, color=AQUA, lw=0))
    yy = y + h - 0.022
    for k, t, rh in rows:
        yc = yy - rh / 2
        if k == "t":
            T(0.1, yc, t, fontsize=18.5, weight="bold", color=DEEP, va="center")
        elif k == "h":
            T(0.1, yc - 0.002, t, fontsize=17, weight="bold", color=INK, va="center")
        else:
            T(0.12, yc, t, fontsize=16, color=INK, va="center")
        yy -= rh
    return h


def axstyle(ax):
    ax.set_facecolor("none")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(EDGE)
    ax.tick_params(colors=SUB, labelsize=14, length=0)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def hbars(ax, labels, vals, colors, texts, tcolors, lab_size=16, pad_ratio=0.02, xmax=1.3, val_size=16):
    axstyle(ax)
    ax.grid(False)
    ys = np.arange(len(vals))[::-1]
    ax.barh(ys, vals, color=colors, height=0.58)
    top = max(vals) if vals else 1
    for y_, v, t, c in zip(ys, vals, texts, tcolors):
        ax.text(v + top * pad_ratio, y_, t, va="center", fontsize=val_size, weight="bold", color=c)
    ax.set_yticks(ys, labels, fontsize=lab_size)
    ax.set_xlim(0, top * xmax)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    return ys


def save(fig, path):
    fig.savefig(path, dpi=DPI, facecolor=BG)
    plt.close(fig)


# ───────── 데이터 ─────────
def series(d):
    m = pd.DataFrame(d["monthly"], columns=["ym", "p", "n"])
    m["t"] = pd.to_datetime(m.ym, format="%Y%m") + pd.offsets.MonthEnd(0)
    return m


def points(d):
    """개별 실거래 (없으면 None) — 날짜, 억"""
    if not d.get("pts"):
        return None
    p = pd.DataFrame(d["pts"], columns=["ymd", "p"])
    p["t"] = pd.to_datetime(p.ymd, format="%Y%m%d", errors="coerce")
    return p.dropna()


def yoy(m: pd.DataFrame) -> float | None:
    """최근 3개월 거래 중앙값 vs 1년 전 같은 3개월 (거래 가중)"""
    last = m.t.max()
    cur = m[m.t > last - pd.DateOffset(months=3)]
    prv = m[(m.t > last - pd.DateOffset(months=15)) & (m.t <= last - pd.DateOffset(months=12))]
    if cur.empty or prv.empty:
        return None
    a = np.average(cur.p, weights=cur.n)
    b = np.average(prv.p, weights=prv.n)
    return (a / b - 1) * 100


def drawdown(m: pd.DataFrame):
    """가장 큰 고점→저점 하락(월 중앙값, 거래 2건 이상 달만)"""
    s = m[m.n >= 2].set_index("t").p
    if len(s) < 2:  # 거래 2건 이상 달이 거의 없는 큰 평형 등은 전체 달로 본다
        s = m.set_index("t").p
    if s.empty:
        return None
    peak_t, peak, best = s.index[0], s.iloc[0], (0, None, None, None, None)
    for t, v in s.items():
        if v > peak:
            peak, peak_t = v, t
        dd = v / peak - 1
        if dd < best[0]:
            best = (dd, peak_t, peak, t, v)
    dd, pt, pv, tt, tv = best
    if tt is None:  # 한 번도 내린 적이 없음 → 하락 카드 없음
        return None
    rec = s[(s.index > tt) & (s >= pv)]
    return {"dd": dd * 100, "peak_t": pt, "peak": pv, "trough_t": tt, "trough": tv,
            "recover_t": rec.index[0] if len(rec) else None}


def jeonse_rate(d):
    """최근 6개월 매매·전세가 둘 다 있을 때만 전세가율(%)"""
    if not d.get("saleMed6") or not d.get("jeonMed6"):
        return None
    return d["jeonMed6"] / d["saleMed6"] * 100


def headlines(d, m):
    out = []
    y = yoy(m)
    if y is not None:
        out.append(f"최근 3개월 거래가, 1년 전보다 {y:+.0f}%")
    mx = d["max"]
    out.append(f"역대 최고 {eok(mx['p'])} ({mx['ym'][:4]}.{mx['ym'][4:]})")
    if d.get("nowVsMax"):
        out.append(f"지금 시세는 역대 최고가의 {d['nowVsMax']:.0f}% 수준")
    jr = jeonse_rate(d)
    if jr is not None:
        out.append(f"전세가율 약 {jr:.0f}% (최근 6개월 중앙값)")
    return out


def josa(word, a="은", b="는"):
    """받침 있으면 a, 없으면 b (숫자·영문 끝은 b)"""
    ch = word[-1] if word else ""
    if "가" <= ch <= "힣":
        return a if (ord(ch) - 0xAC00) % 28 else b
    return b


def dong_of(d):
    return d["addr"].split()[-1]


def my_turnover(d):
    full = d.get("turnover") or []
    me = next((x for x in full if x["name"] == d["name"]), None)
    rank = [x["name"] for x in full].index(me["name"]) + 1 if me else None
    return full, me, rank


# ───────── 카드 ─────────
def card_cover(d, m, path):
    fig, T = canvas(1, "오늘의 한 단지")
    T(0.07, 0.895, d["addr"].replace("경기도 ", ""), fontsize=16, color=SUB, va="center")
    T(0.07, 0.84, d["name"], fontsize=58, weight="bold", color=INK, va="center")
    T(0.07, 0.785, f"{d['built']}년 입주 · 전용 {d['area']} 기준", fontsize=16, color=SUB, va="center")
    r = d["recent"][-1]
    T(0.07, 0.725, eok(r["p"]), fontsize=48, weight="bold", color=DEEP, va="center")
    T(0.07, 0.678, f"최근 실거래 {r['ym'][:4]}.{r['ym'][4:]}.{r['d']} · {r['f']}층", fontsize=16, color=INK,
      va="center")
    ax = fig.add_axes([0.07, 0.48, 0.86, 0.15])
    ax.plot(m.t, m.p, color=DEEP, lw=2.6)
    ax.fill_between(m.t, m.p, m.p.min() * 0.95, color=AQUA, alpha=0.14)
    ax.set_ylim(m.p.min() * 0.95, m.p.max() * 1.08)
    ax.axis("off")
    ax.text(m.t.iloc[0], m.p.max() * 1.08, f"{m.t.iloc[0]:%Y}년부터 월별 실거래 중앙값", fontsize=14, color=SUB,
            va="top")
    hl = headlines(d, m)
    rh = 0.047
    bh = 0.085 + rh * len(hl)
    by = 0.19
    box(fig, 0.07, by, 0.86, bh)
    T(0.1, by + bh - 0.038, "한눈에", fontsize=17, weight="bold", color=DEEP, va="center")
    for i, s in enumerate(hl):
        yc = by + bh - 0.038 - 0.05 - i * rh
        fig.add_artist(Rectangle((0.1, yc - 0.0045 * W / H), 0.009, 0.009 * W / H, transform=fig.transFigure,
                                 color=AQUA, lw=0))
        T(0.125, yc, s, fontsize=18.5, color=INK, va="center")
    box(fig, 0.07, 0.08, 0.86, 0.075, fc=DEEP, ec=DEEP)
    T(0.5, 0.1175, "옆으로 넘겨서 7년 시세 · 하락기 · 전세 · 주변 비교 보기  →", fontsize=16.5, color="white",
      ha="center", va="center", weight="bold")
    save(fig, path)


def card_trend(d, m, path):
    fig, T = canvas(2, "7년 시세")
    mx = d["max"]
    new_high = d["recent"][-1]["p"] >= mx["p"]
    big = "최고가 경신 중" if new_high else f"최고가 대비 {(d['recent'][-1]['p'] / mx['p'] - 1) * 100:+.0f}%"
    T(0.07, 0.868, big, fontsize=44, weight="bold", color=UP if new_high else DOWN, va="center")
    T(0.07, 0.815, f"점 하나 = 실거래 1건 · 선 = 월 중앙값 · {m.t.iloc[0]:%Y.%m} ~ {m.t.iloc[-1]:%Y.%m} · 총 {d['n']}건",
      fontsize=14.5, color=SUB, va="center")
    ax = fig.add_axes([0.1, 0.43, 0.83, 0.35])
    axstyle(ax)
    p = points(d)
    if p is not None:
        ax.scatter(p.t, p.p / 10000, s=22, color=AQUA, alpha=0.45, lw=0, zorder=2)
    ax.plot(m.t, m.p / 10000, color=DEEP, lw=2.2, zorder=3)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}억"))
    ax.set_xlim(m.t.min() - pd.Timedelta(days=25), m.t.max() + pd.Timedelta(days=45))
    ax.tick_params(axis="x", labelbottom=False)
    dd = drawdown(m)
    marks = [] if dd is None else [(dd["peak_t"], dd["peak"], eok(dd["peak"]), "bottom"),
                                   (dd["trough_t"], dd["trough"], eok(dd["trough"]), "top")]
    marks.append((m.t.iloc[-1], m.p.iloc[-1], eok(m.p.iloc[-1]), "bottom"))
    for t, v, lab, va in marks:
        ax.annotate(lab, (t, v / 10000), xytext=(0, 12 if va == "bottom" else -14), textcoords="offset points",
                    ha="center", va=va, fontsize=17, weight="bold", color=INK, zorder=5,
                    bbox=dict(boxstyle="round,pad=0.2", fc=BG, ec="none", alpha=0.85))
    # 월 거래 건수: 반투명 막대 + 막대 아래 숫자
    axv = fig.add_axes([0.1, 0.285, 0.83, 0.105], sharex=ax)
    axv.set_facecolor("none")
    axv.bar(m.t, m.n, width=24, color=DEEP, alpha=0.28, lw=0)
    axv.set_ylim(0, m.n.max() * 1.15)
    for s in ("top", "right", "left"):
        axv.spines[s].set_visible(False)
    axv.spines["bottom"].set_color(EDGE)
    axv.set_yticks([])
    tr = matplotlib.transforms.blended_transform_factory(axv.transData, axv.transAxes)
    for t, n in zip(m.t, m.n):
        axv.text(t, -0.1, f"{n}", transform=tr, ha="center", va="top", fontsize=8.5, color=SUB)
    axv.xaxis.set_major_locator(mdates.YearLocator())
    axv.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axv.tick_params(axis="x", colors=SUB, labelsize=14, length=0, pad=22)
    axv.text(0, 1.0, "월 거래 건수", transform=axv.transAxes, fontsize=14, color=SUB, va="bottom")
    tip(fig, T, 0.085, "점이 몰린 곳이 실제 거래가 많이 된 가격대예요. 거래가 1~2건뿐인 달은 선이 튈 수 있어요.")
    save(fig, path)


def card_drawdown(d, m, path):
    fig, T = canvas(3, "지난 하락기")
    dd = drawdown(m)
    T(0.07, 0.868, f"고점 대비 최대 {dd['dd']:.0f}%", fontsize=44, weight="bold", color=DOWN, va="center")
    T(0.07, 0.815, f"{dd['peak_t']:%Y.%m} {eok(dd['peak'])} → {dd['trough_t']:%Y.%m} {eok(dd['trough'])}"
                   f" · {((dd['trough_t'] - dd['peak_t']).days / 30.4):.0f}개월", fontsize=15.5, color=SUB, va="center")
    seg = m[(m.t >= dd["peak_t"] - pd.DateOffset(months=6))]
    ax = fig.add_axes([0.1, 0.42, 0.83, 0.36])
    axstyle(ax)
    ax.plot(seg.t, seg.p / 10000, color=DEEP, lw=2.4)
    ax.axhline(dd["peak"] / 10000, color=UP, lw=1.5, ls="--")
    ax.text(seg.t.iloc[0], dd["peak"] / 10000, " 직전 고점", fontsize=15, color=UP, va="bottom")
    ax.fill_between(seg.t, seg.p / 10000, dd["peak"] / 10000, where=seg.p < dd["peak"], color=DOWN, alpha=0.12)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}억"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%y.%m"))
    rec = dd["recover_t"]
    msg = (f"고점 회복까지 {((rec - dd['peak_t']).days / 365):.1f}년 ({rec:%Y.%m})" if rec is not None
           else "아직 직전 고점 회복 전")
    pre = m[(m.t > dd["peak_t"] - pd.DateOffset(months=12)) & (m.t <= dd["peak_t"])]
    dur = m[(m.t > dd["peak_t"]) & (m.t <= dd["trough_t"])]
    months_dur = max(1, round((dd["trough_t"] - dd["peak_t"]).days / 30.4))
    box(fig, 0.07, 0.245, 0.86, 0.13)
    T(0.1, 0.345, msg, fontsize=21, weight="bold", color=DEEP, va="center")
    T(0.1, 0.302, f"하락기 거래량: 월 평균 {pre.n.sum() / 12:.0f}건 → {dur.n.sum() / months_dur:.1f}건", fontsize=16.5,
      color=INK, va="center")
    T(0.1, 0.268, "거래가 거의 없는 동안 가격이 내려갔다는 뜻이에요 (팔고 싶어도 잘 안 팔리는 시기)",
      fontsize=15, color=SUB, va="center")
    tip(fig, T, 0.085, "지금 사면 다음 하락기에 이 정도는 견뎌야 할 수 있다는 기준이에요. "
                       "파란 칠은 직전 고점 아래였던 기간이에요.")
    save(fig, path)


def card_jeonse(d, m, path):
    fig, T = canvas(4, "전세")
    jr = jeonse_rate(d)
    headline(T, f"전세가율 {jr:.0f}%", f"최근 6개월 중앙값: 매매 {eok(d['saleMed6'])}({d['nS6']}건) · "
                                     f"전세 {eok(d['jeonMed6'])}({d['nJ6']}건)")
    gap = d["saleMed6"] - d["jeonMed6"]
    _, me_tv, rank = my_turnover(d)
    locked = bool(me_tv) and rank > len(d["turnover"]) / 2
    low = jr < 60  # 낮으면 해설 상자를 넣는다
    if low:
        items = [("① 매매가에는 '미래 가치'가 붙어요",
                  "입지·학군·희소성에 대한 기대는 사는 사람만 누려서 매매가에만 반영돼요. "
                  "전세가는 '지금 살 집'의 사용 가치만큼만 올라요."),
                 ("② 갭이 커서 전세 끼고 사기 어려워요",
                  f"한 채에 {eok(gap)} 안팎이 더 필요해 갭투자로 들어오기 어렵고, 직접 들어가 살 사람 위주로 사게 돼요.")]
        if locked:
            items.append(("③ 그래서 매물이 귀해요",
                          f"최근 1년 손바뀜은 세대의 {me_tv['rate']:.1f}%뿐. 직접 살며 오래 갖고 가는 집주인이 많아 "
                          "'사고 싶어도 매물이 없는' 단지가 돼요."))
        title = (f"매물은 없는데 전세가율은 왜 {jr:.0f}%일까?" if locked else f"전세가율은 왜 {jr:.0f}%일까?")
        why(fig, T, 0.08, title, items)
        gy = 0.08 + why_height(title, items) + 0.025
    else:
        gy = 0.085 + tip(fig, T, 0.085, "전세가율이 높으면 집값 대비 전세가 비싸다는 뜻이에요. 갭(차이)이 작을수록 "
                                       "전세를 끼고 사는 데 필요한 돈이 적어요.") + 0.025
    box(fig, 0.07, gy, 0.86, 0.072)
    T(0.1, gy + 0.036, f"매매-전세 차이 약 {eok(gap)}", fontsize=20, weight="bold", color=DEEP, va="center")
    T(0.9, gy + 0.036, f"전월세 {d['jeonN'] + d['wolseN']}건 중 갱신 {d['renew']}건 (1년)", fontsize=15.5,
      color=SUB, va="center", ha="right")
    j = pd.DataFrame(d["jm"], columns=["ym", "p", "n"])
    j["t"] = pd.to_datetime(j.ym, format="%Y%m")
    s = m[m.t >= j.t.min()]
    cb = gy + 0.072 + 0.06
    ax = fig.add_axes([0.1, cb, 0.83, 0.75 - cb])
    axstyle(ax)
    ax.plot(s.t, s.p / 10000, color=DEEP, lw=2.6, marker="o", ms=6, label="매매")
    ax.plot(j.t, j.p / 10000, color=AQUA, lw=2.6, marker="o", ms=6, label="전세")
    ax.fill_between(s.t, s.p / 10000, np.interp(s.t.astype("int64"), j.t.astype("int64"), j.p) / 10000,
                    color=AQUA, alpha=0.1)
    ax.set_ylim(0, s.p.max() / 10000 * 1.15)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}억"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%y.%m"))
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=15, frameon=False, ncol=2)
    save(fig, path)


def card_near(d, path):
    fig, T = canvas(5, "주변 단지")
    nl = d["nearL"][:8]
    me = d["name"]
    names = [x[0] for x in d["nearL"]]
    rank = names.index(me) + 1 if me in names else None
    headline(T, f"{dong_of(d)} {len(d['nearL'])}곳 중 {rank}위" if rank else f"{dong_of(d)} 주변 비교",
             f"최근 1년 전용 {d.get('areaBand', '80~86')}㎡ 실거래 중앙값 · 3건 이상 단지")
    ax = fig.add_axes([0.45, 0.25, 0.47, 0.52])
    hbars(ax, [f"{short(x[0], 11)} ({x[3][2:]}년)" for x in nl], [x[1] / 10000 for x in nl],
          [HI if x[0] == me else MINT for x in nl], [eok(x[1]) for x in nl],
          [HI if x[0] == me else INK for x in nl], lab_size=17, xmax=1.3, val_size=17)
    tip(fig, T, 0.085, "같은 평형대라도 입주 연도·역 거리·학군에 따라 차이가 커요. 괄호는 입주 연도예요.")
    save(fig, path)


def card_vote(d, path, cands):
    fig, T = canvas(6, "다음 단지는?")
    headline(T, "댓글로 골라 주세요", "가장 많이 나온 단지를 다음 피드로 올려요", size=48)
    y = 0.64
    for i, c in enumerate(cands[:3], 1):
        box(fig, 0.07, y, 0.86, 0.1)
        yc = y + 0.05
        fig.add_artist(Circle((0.125, yc), 0.028, transform=fig.transFigure, color=DEEP, lw=0))
        # 원은 그림 비율 때문에 세로로 눌리므로 가로세로를 맞춘 숫자만 원 위에 둔다
        T(0.125, yc, f"{i}", fontsize=24, weight="bold", color="white", ha="center", va="center")
        T(0.18, yc, c, fontsize=27, color=INK, weight="bold", va="center")
        y -= 0.125
    T(0.07, y + 0.07, "목록에 없는 단지도 OK · 동네 이름과 단지명을 함께 적어 주세요", fontsize=15, color=SUB,
      va="center")
    lines = ["한 계정 1표 · 마감: 내일 오전 9시", "자료: 국토교통부 실거래가 공개시스템(계약일 기준)",
             "참고용 정보이며 매수·매도 권유가 아니에요"]
    bh = 0.05 + 0.036 * len(lines)
    box(fig, 0.07, 0.085, 0.86, bh, fc=SOFT, ec=SOFT)
    for i, s in enumerate(lines):
        T(0.1, 0.085 + bh / 2 + (len(lines) - 1) / 2 * 0.036 - i * 0.036, "· " + s, fontsize=16, color=INK,
          va="center")
    save(fig, path)


def caption(d, m, cands):
    return "\n".join([f"[오늘의 한 단지] {d['name']} ({dong_of(d)})", ""]
                     + [f"• {h}" for h in headlines(d, m)]
                     + ["", "옆으로 넘기면 7년 시세, 지난 하락기, 전세가율, 주변 단지 비교까지 볼 수 있어요.", "",
                        "👇 다음에 볼 단지를 댓글로 골라 주세요",
                        " / ".join(f"{i}.{c}" for i, c in enumerate(cands[:3], 1)), "",
                        "※ 국토교통부 실거래가(계약일 기준, 해제 거래 제외) · 참고용 정보",
                        "", region_tags(d)])


def region_tags(d):
    """주소에서 지역 해시태그를 만든다 (예: 서울특별시 송파구 가락동 → #송파 #송파아파트 #가락동)"""
    parts = (d.get("addr") or "").split()
    tags = []
    for w in parts[1:3]:
        if w.endswith(("구", "시", "군")) and len(w) > 2:
            tags += [f"#{w[:-1]}", f"#{w[:-1]}아파트"]
            break
    if parts and parts[-1].endswith(("동", "읍", "면", "가")):
        tags.append(f"#{parts[-1]}")
    return " ".join(tags + ["#실거래가", "#부동산공부", "#내집마련"])


def card_then(d, path):
    pr = d["peers"]
    fig, T = canvas(0, "그때 그 가격, 지금은?")
    pk = f"{pr['peakYm'][:4]}.{pr['peakYm'][4:]}"
    me_chg = (pr["nowP"] / pr["peakP"] - 1) * 100
    rows = [(d["name"], dong_of(d), pr["peakP"], pr["nowP"], True)] + \
           [(x["name"], x["region"], x["pk"], x["now"], False) for x in pr["then"]]
    rows.sort(key=lambda r: -(r[3] / r[2]))
    best = rows[0]
    rank = [r[4] for r in rows].index(True) + 1
    headline(T, f"같은 가격 {len(rows)}곳 중 {rank}위",
             f"{pk} 고점 무렵 84㎡ 실거래 {eok(pr['peakP'])} 안팎(±5%)이던 수도권 단지 → 최근 6개월", size=44)
    ax = fig.add_axes([0.47, 0.26, 0.45, 0.51])
    axstyle(ax)
    ax.grid(False)
    ys = np.arange(len(rows))[::-1]
    chg = [(r[3] / r[2] - 1) * 100 for r in rows]
    ax.barh(ys, chg, color=[HI if r[4] else MINT for r in rows], height=0.58)
    ax.axvline(0, color=EDGE, lw=1.2)
    for y_, c, r in zip(ys, chg, rows):
        ax.text(c + (1 if c >= 0 else -1), y_, f"{c:+.0f}%  {eok(r[3])}", va="center",
                ha="left" if c >= 0 else "right", fontsize=18, weight="bold", color=HI if r[4] else INK)
    ax.set_yticks(ys, [""] * len(rows))
    for y_, r in zip(ys, rows):  # 단지명(크게)과 지역(작게)을 두 줄로
        ax.text(-0.03, y_ + 0.13, short(r[0], 10), transform=ax.get_yaxis_transform(), ha="right", va="center",
                fontsize=18.5, weight="bold", color=HI if r[4] else INK)
        ax.text(-0.03, y_ - 0.25, r[1], transform=ax.get_yaxis_transform(), ha="right", va="center",
                fontsize=14, color=SUB)
    lo, hi = min(chg + [0]), max(chg + [0])
    ax.set_xlim(lo - (hi - lo) * 0.75 - 4, hi + (hi - lo) * 0.75 + 4)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    tip(fig, T, 0.085, f"고점 이후 이 단지는 {me_chg:+.0f}%. 같은 값에 시작했어도 지금은 이만큼 갈렸어요. "
                       f"가장 많이 오른 곳은 {short(best[0], 9)}예요.")
    save(fig, path)


def card_near_now(d, path):
    pr = d["peers"]
    fig, T = canvas(0, "지금 비슷한 가격대")
    headline(T, f"요즘 {eok(pr['nowP'])}이면", "최근 6개월 84㎡ 실거래 중앙값이 ±5% 안인 수도권 단지")
    rh, gap = 0.062, 0.01
    y = 0.765 - rh
    for x in pr["near"][:8]:
        box(fig, 0.07, y, 0.86, rh)
        yc = y + rh / 2
        T(0.1, yc + 0.011, short(x["name"], 14), fontsize=18.5, weight="bold", color=INK, va="center")
        T(0.1, yc - 0.015, f"{x['region']} · {x['built']}년 입주 · {x['n']}건", fontsize=14.5, color=SUB, va="center")
        T(0.9, yc, eok(x["now"]), fontsize=21, weight="bold", color=DEEP, ha="right", va="center")
        y -= rh + gap
    tip(fig, T, 0.085, "가격만 같을 뿐 연식·역 거리·학군은 달라요. '이 돈이면 어디까지 볼 수 있나'를 "
                       "가늠하는 용도로 보세요.")
    save(fig, path)


def card_area(d, path):
    fig, T = canvas(0, "주력 평형")
    mix = d["areaMix"][:5]
    top = mix[0]
    headline(T, f"전용 {top[0]}㎡가 {top[2]:.0f}%", f"최근 5년 이 단지 매매 {d['n5']}건 기준 (전용면적별)")
    st = d.get("structure")
    ax = fig.add_axes([0.3, 0.47 if st else 0.3, 0.62, 0.3 if st else 0.47])
    hbars(ax, [f"{m[0]}㎡\n(약 {m[0] * 1.33 / 3.3058:.0f}평형)" for m in mix], [m[2] for m in mix],
          [DEEP if i == 0 else MINT for i in range(len(mix))], [f"{m[2]:.0f}% ({m[1]}건)" for m in mix],
          [INK] * len(mix), xmax=1.55, lab_size=20, val_size=21)
    if st:
        box(fig, 0.07, 0.26, 0.86, 0.14)
        T(0.1, 0.36, f"{top[0]}㎡ 구조", fontsize=16, weight="bold", color=DEEP, va="center")
        T(0.1, 0.305, st, fontsize=21, weight="bold", color=INK, va="center")
    tip(fig, T, 0.085, "거래가 가장 많은 평형이 이 단지의 시세 기준이 돼요. 면적은 전용 기준, "
                       "평형은 흔히 부르는 공급 기준 대략값이에요.")
    save(fig, path)


def card_school(d, path):
    sc = d["schools"]
    fig, T = canvas(0, "학교")
    e = sc["elem"][0]
    headline(T, f"초등학교 직선 {e['m']}m", "단지 중심에서 가장 가까운 학교 · 직선거리 (실제 배정 학교와 다를 수 있음)")
    y = 0.765
    yr = None
    rh = 0.088
    for title, lst in (("초등학교", sc["elem"]), ("중학교", sc["mid"])):
        T(0.07, y - 0.012, title, fontsize=17, weight="bold", color=DEEP, va="center")
        y -= 0.035
        for x in lst[:2]:
            box(fig, 0.07, y - rh, 0.86, rh)
            yc = y - rh / 2
            T(0.1, yc + 0.015, x["name"], fontsize=20, weight="bold", color=INK, va="center")
            T(0.9, yc, f"{x['m']:,}m", fontsize=22, weight="bold", color=AQUA, ha="right", va="center")
            if x.get("classes"):
                yr = x.get("yr") or yr
                det = f"학급 {x['classes']:.0f}개 · 학생 {x['students']:,.0f}명 · 학급당 {x['perClass']:.1f}명"
            else:
                det = "학급 정보 없음"
            T(0.1, yc - 0.019, det, fontsize=15.5, color=SUB, va="center")
            y -= rh + 0.012
        y -= 0.022
    tip(fig, T, 0.085, (f"학급·학생 수는 학교알리미 {yr}년 공시 기준이에요. " if yr else "")
        + "통학구역은 교육지원청 학구도에서 꼭 확인하세요.")
    save(fig, path)


# ───────── 상가 지도 ─────────
_R = 6378137.0
STORE_COLORS = {"학원·교습": "#1E9E5A", "병원·의원": "#2F6FD6", "기타": "#E03B3B"}  # 초록·파랑·빨강 (색약도 구별되는 밝기 차)


def merc(lon, lat):
    return _R * np.radians(lon), _R * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))


def basemap(lon0, lat0, half_m, z=16):
    """옅은 회색 지도 바탕 (OpenStreetMap 타일을 흑백으로) — 실패하면 None"""
    try:
        import io

        import requests
        from PIL import Image
        n = 2 ** z
        dlat = half_m / 111320
        dlon = half_m / (111320 * math.cos(math.radians(lat0)))

        def tile(lon, lat):
            x = (lon + 180) / 360 * n
            y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
            return x, y
        x0, y0 = tile(lon0 - dlon, lat0 + dlat)
        x1, y1 = tile(lon0 + dlon, lat0 - dlat)
        tx0, ty0, tx1, ty1 = int(x0), int(y0), int(x1), int(y1)
        img = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), "white")
        s = requests.Session()
        s.headers["User-Agent"] = "apt-cards/1.0"
        for tx in range(tx0, tx1 + 1):
            for ty in range(ty0, ty1 + 1):
                r = s.get(f"https://tile.openstreetmap.org/{z}/{tx}/{ty}.png", timeout=15)
                r.raise_for_status()
                img.paste(Image.open(io.BytesIO(r.content)).convert("RGB"), ((tx - tx0) * 256, (ty - ty0) * 256))

        def unt(x, y):  # 타일 좌표 → 경위도
            lon = x / n * 360 - 180
            lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
            return lon, lat
        lw, lt = unt(tx0, ty0)
        le, lb = unt(tx1 + 1, ty1 + 1)
        (xa, ya), (xb, yb) = merc(lw, lt), merc(le, lb)
        g = np.asarray(img.convert("L"), dtype=float) / 255
        return g, (xa, xb, yb, ya)
    except Exception as e:  # noqa: BLE001
        print(f"[지도] 바탕 타일 실패 → 무늬 없이 그림: {e}")
        return None


def card_stores(d, path):
    st = d["stores"]
    geo = d.get("geo") or {}
    fig, T = canvas(0, "생활 인프라")
    headline(T, f"반경 {st['radius']}m 상가 {st['total']:,}곳", "단지 중심 기준 · 소상공인시장진흥공단 상가정보 (분기 갱신)",
             size=44)
    pts = st.get("pts") or []
    if geo.get("lon") and pts:
        lon0, lat0 = float(geo["lon"]), float(geo["lat"])
        k = 1 / math.cos(math.radians(lat0))  # 메르카토르 1m 보정
        axw, axh = 0.86, 0.44
        ax = fig.add_axes([0.07, 0.3, axw, axh])
        half_x = 760
        half_y = half_x * (axh * H) / (axw * W)
        cx, cy = merc(lon0, lat0)
        bm = basemap(lon0, lat0, max(half_x, half_y) * 1.05)
        if bm is not None:
            g, ext = bm
            ax.imshow(g, extent=ext, cmap="gray", vmin=0.35, vmax=1, alpha=0.45, zorder=0, interpolation="bilinear")
        else:
            ax.set_facecolor("#E9EEEF")
        ax.add_patch(Circle((cx, cy), st["radius"] * k, fc=AQUA, alpha=0.06, ec=AQUA, lw=1.6, ls="--", zorder=1))
        df = pd.DataFrame([(p[0], p[1], p[2] if len(p) > 2 else "") for p in pts], columns=["lon", "lat", "g"])
        x, y = merc(df.lon.values.astype(float), df.lat.values.astype(float))
        cell = 45 * k  # 약 45m 칸으로 묶어 점 크기 = 상가 수
        df["i"] = np.round((x - cx) / cell).astype(int)
        df["j"] = np.round((y - cy) / cell).astype(int)
        df["c"] = df.g.map(lambda g: g if g in STORE_COLORS else "기타")
        # 기타 상가를 먼저 깔고, 학원·병원은 위에 올려 겹쳐도 보이게 한다
        drawn = []  # (x, y, 개수) — 단지 이름표를 점이 없는 쪽에 두려고 모아 둔다
        for c, z, dx in (("기타", 3, 0), ("병원·의원", 4, -0.2), ("학원·교습", 4, 0.2)):
            sub = df[df.c == c]
            if sub.empty:
                continue
            cnt = sub.groupby(["i", "j"]).size()
            gx = cx + (np.array([i for i, _ in cnt.index]) + dx) * cell  # 같은 칸이면 학원·병원을 좌우로 살짝 비켜 둔다
            gy = cy + np.array([j for _, j in cnt.index]) * cell
            ax.scatter(gx, gy, s=14 + 16 * cnt.values, color=STORE_COLORS[c], alpha=0.5, lw=0, zorder=z)
            drawn += list(zip(gx, gy, cnt.values))
        ax.scatter([cx], [cy], s=230, marker="s", color=DEEP, ec="white", lw=2, zorder=5)
        ax.set_xlim(cx - half_x * k, cx + half_x * k)
        ax.set_ylim(cy - half_y * k, cy + half_y * k)
        # 이름표 자리: 8방향×3거리 후보 중 상가 점과 가장 덜 겹치는 곳 (같으면 가까운 곳)
        mpp = 2 * half_x * k / (axw * W * DPI)  # 지도 1픽셀 = 몇 m(메르카토르)
        bw = (len(d["name"]) * 16 * DPI / 72 * 0.98 + 26) * mpp / 2
        bh_ = 40 * mpp / 2
        best = None
        for dist in (150, 230, 320):
            for ang in range(0, 360, 45):
                lx_ = cx + math.cos(math.radians(ang)) * dist * k * 1.6
                ly_ = cy + math.sin(math.radians(ang)) * dist * k
                if abs(lx_ - cx) + bw > half_x * k * 0.97 or abs(ly_ - cy) + bh_ > half_y * k * 0.97:
                    continue
                hit = sum(n for x_, y_, n in drawn
                          if abs(x_ - lx_) < bw + 30 * k and abs(y_ - ly_) < bh_ + 30 * k)
                sc_ = (hit, dist)
                if best is None or sc_ < best[0]:
                    best = (sc_, lx_, ly_)
        _, lx_, ly_ = best if best else ((0, 0), cx, cy - 150 * k)
        ax.annotate(d["name"], (cx, cy), xytext=(lx_, ly_), textcoords="data", ha="center", va="center",
                    fontsize=16, weight="bold", color=DEEP, zorder=6,
                    bbox=dict(boxstyle="round,pad=0.35", fc="white", ec=EDGE, alpha=0.96),
                    arrowprops=dict(arrowstyle="-", color=DEEP, lw=1.4, shrinkA=0, shrinkB=7))
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color(EDGE)
            s.set_linewidth(1.3)
        from matplotlib.lines import Line2D
        hs = [Line2D([], [], marker="o", ls="", ms=10, mfc=STORE_COLORS[c], mec="none", alpha=0.6, label=lab)
              for c, lab in (("학원·교습", "학원·교습"), ("병원·의원", "병원·의원"), ("기타", "그 밖의 상가"))]
        # 범례는 지도 밖(위)으로 — 상가 점을 가리지 않게
        fig.legend(handles=hs, loc="center left", bbox_to_anchor=(0.06, 0.762), fontsize=14.5, frameon=False,
                   ncol=3, handletextpad=0.3, columnspacing=1.3)
        T(0.93, 0.762, "점이 클수록 상가가 많은 곳 · 점선은 반경 500m", fontsize=13.5, color=SUB, ha="right", va="center")
        ax.text(ax.get_xlim()[1] - 20 * k, ax.get_ylim()[0] + 20 * k, "© OpenStreetMap", fontsize=9, color=SUB,
                ha="right", va="bottom", zorder=7)
        gtop = 0.27
    else:
        gtop = 0.77
    g = [x for x in st["groups"] if x[1] > 0][:8]
    rows = math.ceil(len(g) / 2)
    rh = 0.042
    bh = 0.03 + rh * rows
    by = gtop - bh
    box(fig, 0.07, by, 0.86, bh)
    for i, (nm, c) in enumerate(g):
        col, row = i % 2, i // 2
        yc = by + bh - 0.015 - rh / 2 - row * rh
        x0 = 0.1 + col * 0.43
        col_ = STORE_COLORS.get(nm)
        if col_:
            fig.add_artist(Ellipse((x0 + 0.008, yc), 0.016, 0.016 * W / H, transform=fig.transFigure, color=col_, lw=0))
        T(x0 + (0.025 if col_ else 0), yc, nm, fontsize=17, color=INK, va="center",
          weight="bold" if (i < 2 or col_) else "normal")
        T(x0 + 0.37, yc, f"{c}곳", fontsize=17, color=col_ or (DEEP if i < 2 else SUB), va="center", ha="right",
          weight="bold")
    fig.add_artist(plt.Line2D([0.5, 0.5], [by + 0.015, by + bh - 0.015], color=EDGE, lw=1,
                              transform=fig.transFigure))
    if by > 0.17:
        tip(fig, T, 0.085, "업종 이름으로 묶은 개수예요. 영업 중 등록 업소 기준이라 실제와 조금 다를 수 있어요.")
    save(fig, path)


# ───────── 회전율 ─────────
def _pyeong_price(ppa):
    """㎡당 만원 → 3.3㎡(평)당 만원"""
    return ppa * 3.3058


def turnover_notes(d, full, me):
    """1위 단지와 이 단지의 회전율을 실거래 사실(입주연도·평당가·세대수)로 풀어 쓴 해설"""
    info = d.get("dongInfo") or {}
    top = full[0]
    items = []
    if me and top["name"] != me["name"]:
        ti, mi = info.get(top["name"], {}), info.get(me["name"], {})
        facts = []
        if ti.get("built"):
            facts.append(f"{ti['built']}년 입주")
        if ti.get("ppa"):
            facts.append(f"전용 평당 {_pyeong_price(ti['ppa']):,.0f}만")
        facts.append(f"{top['hh']:,}세대")
        why_ = []
        if ti.get("ppa") and mi.get("ppa") and ti["ppa"] < mi["ppa"] * 0.85:
            why_.append(f"평당가가 {me['name']}의 {ti['ppa'] / mi['ppa'] * 100:.0f}% 수준이라 첫 집·신혼 수요가 "
                        "들어오기 쉽고, 몇 년 살다 상급지로 갈아타는 '징검다리'가 되기 쉬워요.")
        if ti.get("built") and mi.get("built") and str(ti["built"]) < str(mi["built"]):
            why_.append("상대적 구축이라 오래 눌러살기보다 팔고 옮기는 집주인이 많은 편이에요.")
        if top["hh"] < 600:
            why_.append(f"세대수가 {top['hh']:,}로 적어 몇 건만 거래돼도 비율이 크게 올라가요.")
        if not why_:
            why_.append("매물이 꾸준히 나오고 그만큼 사는 사람도 있어 거래가 잘 도는 단지예요.")
        items.append((f"1위 {short(top['name'], 12)} ({' · '.join(facts)})", " ".join(why_[:2])))
    if me:
        rank = [x["name"] for x in full].index(me["name"]) + 1
        if rank > len(full) / 2:
            items.append((f"{short(me['name'], 12)}{josa(short(me['name'], 12))} {len(full)}곳 중 {rank}위 — '안 팔아서' 적어요",
                          "살기 좋으면 근처에 옮겨 갈 더 나은 집이 마땅치 않고, 팔면 양도세·취득세·이사비 등 "
                          "갈아타기 비용이 커요. 집주인이 매물을 거두면 거래가 줄어요. "
                          "회전율이 낮다 = 인기가 없다가 아니라 '매물 잠김'에 가까워요."))
        else:
            items.append((f"{short(me['name'], 12)}{josa(short(me['name'], 12))} {len(full)}곳 중 {rank}위",
                          "매물이 비교적 자주 나와 원하는 동·층을 고를 여지가 있는 편이에요."))
    return items


def card_turnover(d, path):
    full, me, _ = my_turnover(d)
    tv = full[:8] if (me is None or me in full[:8]) else full[:7] + [me]  # 이 단지는 항상 표시
    fig, T = canvas(0, "거래 회전율")
    headline(T, f"1년간 세대의 {me['rate']:.1f}% 손바뀜" if me else "같은 동 거래 회전율",
             f"{dong_of(d)} 단지별 최근 1년 매매 건수 ÷ 세대수 (전 평형)", size=42)
    items = turnover_notes(d, full, me)
    title = "왜 이런 순위가 나올까?"
    bottom = 0.08 + why_height(title, items) + 0.035
    ax = fig.add_axes([0.4, bottom, 0.5, 0.77 - bottom])
    hbars(ax, [short(x["name"], 12) for x in tv], [x["rate"] for x in tv],
          [HI if x["name"] == d["name"] else MINT for x in tv],
          [f"{x['rate']:.1f}% ({x['n12']}/{x['hh']:,})" for x in tv],
          [HI if x["name"] == d["name"] else INK for x in tv], lab_size=16, pad_ratio=0.015, xmax=1.75,
          val_size=15)
    why(fig, T, 0.08, title, items)
    save(fig, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--out", default="insta_apt_out")
    a = ap.parse_args()
    d = json.loads(pathlib.Path(a.data).read_text(encoding="utf-8"))
    m = series(d)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cands = [x[0] for x in d["nearL"] if x[0] != d["name"]][:3]
    pr = d.get("peers") or {}
    plan = [("cover", lambda p: card_cover(d, m, p)), ("trend", lambda p: card_trend(d, m, p))]
    if drawdown(m) is not None:
        plan.append(("drawdown", lambda p: card_drawdown(d, m, p)))
    if pr.get("then"):
        plan.append(("then", lambda p: card_then(d, p)))
    if pr.get("near"):
        plan.append(("nearnow", lambda p: card_near_now(d, p)))
    if jeonse_rate(d) is not None:
        plan.append(("jeonse", lambda p: card_jeonse(d, m, p)))
    if d.get("areaMix"):
        plan.append(("area", lambda p: card_area(d, p)))
    if d.get("schools") and d["schools"].get("elem"):
        plan.append(("school", lambda p: card_school(d, p)))
    if d.get("stores") and d["stores"].get("total"):
        plan.append(("stores", lambda p: card_stores(d, p)))
    plan.append(("near", lambda p: card_near(d, p)))
    if d.get("turnover"):
        plan.append(("turnover", lambda p: card_turnover(d, p)))
    plan.append(("vote", lambda p: card_vote(d, p, cands)))
    global TOTAL
    TOTAL = len(plan)
    for old in out.glob("card_*.png"):
        old.unlink()
    ps = []
    for i, (_, fn) in enumerate(plan, 1):
        ps.append(out / f"card_{i:02d}.png")
        fn(ps[-1])
    (out / "caption.txt").write_text(caption(d, m, cands), encoding="utf-8")
    print(f"[카드] {len(ps)}장 만들었어요")


if __name__ == "__main__":
    main()
