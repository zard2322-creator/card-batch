"""한글 글꼴 등록 (import 만 하면 적용)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager


def _pick_font():
    want = ["Noto Sans CJK KR", "NanumGothic", "Noto Sans KR", "Malgun Gothic",
            "AppleGothic", "Apple SD Gothic Neo"]
    have = {f.name for f in font_manager.fontManager.ttflist}
    for w in want:
        if w in have:
            return w
    return None


FONT = _pick_font()
if FONT:
    plt.rcParams["font.family"] = FONT
plt.rcParams["axes.unicode_minus"] = False


def wlen(s):
    return sum(1 if ord(ch) > 0x2E80 else 0.56 for ch in s)


def wrap(s, width, lines=2):
    out, cur = [], ""
    for word in str(s).split(" "):
        cand = (cur + " " + word).strip()
        if wlen(cand) <= width:
            cur = cand
        else:
            if cur:
                out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][: max(1, len(out[-1]) - 1)] + "…"
    return out
