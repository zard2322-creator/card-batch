"""단지 이름만으로 시군구 코드·법정동·국토부 표기 단지명·면적대를 찾는다 (카드 요청용).

python apt_find.py --apt 자연앤힐스테이트         → GITHUB_OUTPUT 에 ok, lawd, dong, apt, addr, area
python apt_find.py --apt 자연앤힐스테이트 --area 88-95

수도권 시군구의 최근 3개월 매매 실거래(캐시 우선)에서 이름이 맞는 단지를 찾는다.
여러 단지가 걸리면 후보를 결과 파일(message.txt)에 남기고 ok=0 으로 끝낸다.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import os
import pathlib
from concurrent.futures import ThreadPoolExecutor

import apt_fetch as af
from apt_extra import SGG

ROOT = pathlib.Path(__file__).parent


def addr_of(code: str, dong: str) -> str:
    """'41117' + '원천동' → '경기도 수원시 영통구 원천동'"""
    parts = SGG.get(code, "").split()
    if not parts:
        return dong
    sido = af.SIDO.get(code[:2], "")
    city = [] if code[:2] in ("11", "28") else [parts[0] + "시"]
    return " ".join([sido] + city + parts[1:] + [dong])


def last_months(n=3):
    """지난달부터 거꾸로 n달 (이번 달은 신고가 덜 들어와 뺀다)"""
    t = dt.date.today().replace(day=1) - dt.timedelta(days=1)
    return af.months_back(n, t)


def scan(months, codes=None):
    """시군구×월 실거래에서 (코드, 동, 단지명) → 면적 목록 (codes를 주면 그 코드만)"""
    jobs = [(c, m) for c in (codes or SGG) for m in months]

    def one(job):
        c, m = job
        try:
            return c, af.fetch("trade", c, m, False)
        except Exception as e:  # noqa: BLE001
            print(f"[찾기] {c} {m} 실패: {e}")
            return c, []
    found = collections.defaultdict(list)
    with ThreadPoolExecutor(8) as ex:
        for c, rows in ex.map(one, jobs):
            for it in rows:
                r = af.trade_row(it)
                if not r["cancel"]:
                    found[(c, r["dong"], r["apt"])].append(r["a"])
    return found


def pick(query, found):
    q = af.norm(query)
    exact = [k for k in found if af.norm(k[2]) == q]
    if len(exact) == 1:
        return exact, []
    part = [k for k in found if len(q) >= 3 and (q in af.norm(k[2]) or af.norm(k[2]) in q and len(af.norm(k[2])) >= 4)]
    hits = exact or part
    if len(hits) == 1:
        return hits, []
    return [], sorted(hits, key=lambda k: -len(found[k]))[:8]


def in_band(areas, want):
    """'80-86' 범위에 드는 거래가 하나라도 있는지 (범위를 못 읽으면 막지 않음)"""
    try:
        lo, hi = map(float, want.split("-"))
    except ValueError:
        return True
    return any(lo <= x <= hi for x in areas)


def area_band(areas, want=""):
    if want:
        return want
    if any(80 <= a <= 86 for a in areas):
        return "80-86"
    common = collections.Counter(int(a) for a in areas).most_common(1)[0][0]
    return f"{common - 3}-{common + 3}"


def tell(text):
    """안내 메시지는 공개 실행 기록에 남기지 않고 결과 파일(비공개 저장소로 보관)에만 적는다"""
    d = pathlib.Path(os.getenv("RESULT_DIR") or "insta_apt_out")
    d.mkdir(parents=True, exist_ok=True)
    (d / "message.txt").write_text(text + "\n", encoding="utf-8")
    print("[찾기] 안내 메시지를 결과 파일에 저장했어요")


def mask(*vals):
    """단지명·동·주소가 공개 실행 기록에 찍히지 않게 가린다"""
    for v in vals:
        v = str(v or "").strip()
        for part in {v, *v.split()}:
            if len(part) >= 2 and not part.isdigit():
                print(f"::add-mask::{part}")


def out(**kw):
    mask(kw.get("apt"), kw.get("dong"), kw.get("addr"))
    if kw.get("lawd"):
        print(f"::add-mask::{kw['lawd']}")
    gh = os.getenv("GITHUB_OUTPUT")
    lines = [f"{k}={v}" for k, v in kw.items()]
    print("\n".join(lines))
    if gh:
        with open(gh, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apt", required=True)
    ap.add_argument("--lawd", default="")
    ap.add_argument("--dong", default="")
    ap.add_argument("--addr", default="")
    ap.add_argument("--area", default="")
    a = ap.parse_args()
    if a.lawd == "41590":  # 화성시는 2026년 2월 4개 구로 나뉘어 옛 코드로는 거래가 안 나온다
        print("[찾기] 41590(옛 화성시) 코드는 쓰지 않고 구 코드를 자동으로 찾아요")
        a.lawd = ""
    years = min(21, max(1, int(os.getenv("YEARS") or 7)))  # 워크플로의 수집 기간(년)과 같게
    if a.lawd:  # 코드를 넣었으면 (면적까지 넣었어도) 긴 수집 전에 그 시군구 매매에서 단지명·면적을 먼저 확인한다
        # 8개씩 동시에 받고, apt_fetch.py와 같은 캐시를 쓰므로 다음 단계에서 매매는 다시 받지 않는다
        found = scan(last_months(12 * years), [a.lawd])
        if a.dong:
            found = {k: v for k, v in found.items() if k[1] == a.dong}
        hit, cands = pick(a.apt, found)
        if hit:
            c, dong, name = hit[0]
            areas = found[hit[0]]
            if a.area and not in_band(areas, a.area):  # 이 면적 거래가 없으면 수집 전에 멈추고 있는 면적을 알려 줌
                tops = collections.Counter(round(x) for x in areas).most_common(4)
                body = "\n".join(f"• {x - 3}-{x + 3} (전용 {x}㎡, {n}건)" for x, n in tops)
                tell(f"📐 {name}에는 전용 {a.area}㎡ 매매(최근 {years}년)가 없어요. 면적을 아래처럼 넣어 다시 보내 주세요.\n{body}")
                out(ok=0)
                return
            out(ok=1, lawd=c, dong=dong, apt=name, addr=a.addr or addr_of(c, dong),
                area=area_band(areas, a.area))
            return
        if a.dong and found:  # 동은 맞는데 이 이름의 매매 기록이 없음 → 실패 대신 안내 메시지를 남기고 끝냄
            names = sorted({k[2] for k in found}, key=lambda n: -sum(len(v) for k, v in found.items() if k[2] == n))
            body = "\n".join(f"• {n}" for n in (cands and [k[2] for k in cands] or names)[:12])
            tell(f"🔎 '{a.apt}'는 {a.dong} 매매 실거래(최근 {years}년)에 없어요. 새 아파트면 아직 분양권·입주권 "
                 f"거래만 있을 수 있어요. {a.dong}에 있는 단지:\n{body}")
            out(ok=0)
            return
        print("[찾기] 입력한 지역에서 못 찾아 수도권 전체에서 다시 찾아요")
    found = scan(last_months(3))
    hit, cands = pick(a.apt, found)
    if not hit:
        # 최근 3개월에 거래가 없던 단지일 수 있어 1년치로 한 번 더 본다
        found = scan(last_months(12))
        hit, cands = pick(a.apt, found)
    if hit:
        c, dong, name = hit[0]
        out(ok=1, lawd=c, dong=dong, apt=name, addr=addr_of(c, dong), area=area_band(found[hit[0]], a.area))
        tell(f"🏢 '{a.apt}' → {name} ({addr_of(c, dong)})로 찾았어요. 카드를 만들어요.")
        return
    if cands:
        body = "\n".join(f"• {k[2]} ({SGG.get(k[0], k[0])} {k[1]})" for k in cands)
        tell(f"🔎 '{a.apt}'로 여러 단지가 나왔어요. 아래 이름 그대로 다시 보내 주세요.\n{body}")
    else:
        tell(f"🔎 '{a.apt}'를 수도권 최근 1년 실거래에서 찾지 못했어요. 국토부 표기(예: 자연앤힐스테이트, "
             f"수원아이파크시티2단지)로 다시 보내 주세요.")
    out(ok=0)


if __name__ == "__main__":
    main()
