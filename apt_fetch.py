"""공공데이터포털 실거래가 API → insta_apt.py 입력 JSON.

python apt_fetch.py --lawd 41117 --dong 이의동 --apt 자연앤힐스테이트 --out apt_data/jayeon_hillstate.json

키: 환경변수 DATA_GO_KR_KEY (공공데이터포털 '일반 인증키', Decoding 값 권장)
API: 국토교통부_아파트 매매 실거래가 상세 자료 / 국토교통부_아파트 전월세 실거래가 자료
     / 국토교통부_아파트 분양권전매 실거래가 자료 (등기 전 신축의 분양권·입주권 거래 → silvTrades, 키 미승인이면 건너뜀)
지난 달 이전 응답은 apt_cache/에 저장해 다시 부르지 않는다(최근 3개월은 신고가 늦게 들어오므로 매번 새로 받음).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import statistics
import sys
import time
import xml.etree.ElementTree as ET

import requests

ROOT = pathlib.Path(__file__).resolve().parent
CACHE = ROOT / "apt_cache"
TRADE = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"
RENT = "https://apis.data.go.kr/1613000/RTMSDataSvcAptRent/getRTMSDataSvcAptRent"
SILV = "https://apis.data.go.kr/1613000/RTMSDataSvcSilvTrade/getRTMSDataSvcSilvTrade"
SIDO = {"11": "서울특별시", "41": "경기도", "28": "인천광역시"}


# ---------- API ----------

def avg10(mine):
    """같은 평형 최근 실거래 10건 평균 + 1년 전 같은 방식 평균 (기본 가격 지표)."""
    import datetime as _dt
    key = lambda r: r["ym"] + str(r["d"]).zfill(2)  # noqa: E731
    last = mine[-10:]
    out = {"avg10": sum(r["p"] for r in last) / len(last), "avg10N": len(last),
           "avg10From": key(last[0]), "avg10To": key(last[-1])}
    cut = (_dt.datetime.strptime(key(mine[-1]), "%Y%m%d") - _dt.timedelta(days=365)).strftime("%Y%m%d")
    prev = [r for r in mine if key(r) <= cut][-10:]
    if prev:
        out["avg10Prev"] = sum(r["p"] for r in prev) / len(prev)
        out["avg10Yoy"] = (out["avg10"] / out["avg10Prev"] - 1) * 100
    return out

def _key() -> str:
    k = "".join((os.getenv("DATA_GO_KR_KEY") or "").split())
    if not k:
        sys.exit("DATA_GO_KR_KEY 없음 (GitHub Secrets 또는 환경변수)")
    return requests.utils.unquote(k)  # Encoding 키를 넣어도 동작하게


def _call(url: str, lawd: str, ym: str) -> list[dict]:
    rows, page = [], 1
    while True:
        body = ""
        for attempt in range(6):
            try:
                r = requests.get(url, params={"serviceKey": _key(), "LAWD_CD": lawd, "DEAL_YMD": ym,
                                              "pageNo": page, "numOfRows": 1000}, timeout=(10, 15))
                body = r.text[:200]
                root = ET.fromstring(r.content)
                # 공공데이터 게이트웨이가 간헐적으로 HTTP_ERROR·시간초과로 거절함 → 쉬었다 다시
                if any(t in r.text for t in ("HTTP_ERROR", "SERVICETIMEOUT", "APPLICATION_ERROR", "PER_SECOND")) and attempt < 5:
                    time.sleep(5 * 2 ** attempt)
                    continue
                break
            except (requests.RequestException, ET.ParseError) as e:
                if attempt == 5:
                    raise RuntimeError(f"{ym} 호출 실패: {e} / 응답: {body}")
                # 접속 자체가 안 되면(게이트웨이 일시 장애) 조금 더 쉬었다 다시: 5·10·15·20·25초 (실패 실행이 길어지지 않게 짧게)
                wait = 5 * (attempt + 1) if isinstance(e, requests.ConnectionError) else 2 * (attempt + 1)
                print(f"\n[{ym}] 접속 실패, {wait}초 뒤 다시 ({attempt + 1}/5): {type(e).__name__}", flush=True)
                time.sleep(wait)
        code = (root.findtext(".//resultCode") or "").strip()
        if code not in ("00", "000"):
            why = " / ".join(x for x in (root.findtext(".//resultMsg"), root.findtext(".//errMsg"),
                                          root.findtext(".//returnAuthMsg")) if x) or body
            raise RuntimeError(f"API 오류 {code}: {why} (키 승인 직후면 1~2시간 뒤 다시 시도)")
        items = [{c.tag: (c.text or "").strip() for c in it} for it in root.iter("item")]
        rows += items
        total = int(root.findtext(".//totalCount") or 0)
        if page * 1000 >= total or not items:
            return rows
        page += 1


def fetch(kind: str, lawd: str, ym: str, fresh: bool) -> list[dict]:
    CACHE.mkdir(exist_ok=True)
    f = CACHE / f"{kind}_{lawd}_{ym}.json"
    if f.exists() and not fresh:
        return json.loads(f.read_text(encoding="utf-8"))
    rows = _call({"trade": TRADE, "rent": RENT, "silv": SILV}[kind], lawd, ym)
    f.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    time.sleep(0.2)
    return rows


# ---------- 정리 ----------
def months_back(n: int, today: dt.date) -> list[str]:
    y, m, out = today.year, today.month, []
    for _ in range(n):
        out.append(f"{y}{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def norm(s: str) -> str:
    return "".join((s or "").split()).replace("아파트", "")


def num(s: str) -> float:
    try:
        return float(str(s).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def trade_row(it: dict) -> dict:
    return {"apt": it.get("aptNm", ""), "seq": it.get("aptSeq", ""), "dong": it.get("umdNm", ""),
            "built": it.get("buildYear", ""), "a": num(it.get("excluUseAr")), "p": num(it.get("dealAmount")),
            "f": int(num(it.get("floor"))), "ym": f"{it.get('dealYear')}{int(num(it.get('dealMonth'))):02d}",
            "d": f"{int(num(it.get('dealDay'))):02d}", "cancel": (it.get("cdealType") or "").strip() != "",
            "sgg": it.get("sggCd", ""), "umd": it.get("umdCd", ""), "jibun": it.get("jibun", ""),
            "direct": "직" in (it.get("dealingGbn") or "")}


def rent_row(it: dict) -> dict:
    return {"apt": it.get("aptNm", ""), "seq": it.get("aptSeq", ""), "dong": it.get("umdNm", ""),
            "a": num(it.get("excluUseAr")), "dep": num(it.get("deposit")), "mon": num(it.get("monthlyRent")),
            "ym": f"{it.get('dealYear')}{int(num(it.get('dealMonth'))):02d}",
            "renew": (it.get("useRRRight") or "").strip() == "사용"}


def silv_row(it: dict) -> dict:
    """분양권·입주권 거래 (준공 후 등기 전 신축도 여기로 신고됨)"""
    return {"apt": it.get("aptNm", ""), "dong": it.get("umdNm", ""), "a": num(it.get("excluUseAr")),
            "p": num(it.get("dealAmount")), "f": int(num(it.get("floor"))),
            "ym": f"{it.get('dealYear')}{int(num(it.get('dealMonth'))):02d}",
            "d": f"{int(num(it.get('dealDay'))):02d}", "cancel": (it.get("cdealType") or "").strip() != "",
            "gbn": (it.get("ownershipGbn") or "").strip(), "direct": "직" in (it.get("dealingGbn") or "")}


def med(xs):
    return float(statistics.median(xs)) if xs else 0.0


def build(trades, rents, name, dong, addr, lo, hi, today, years) -> dict:
    is_me = lambda r: r["dong"] == dong and norm(r["apt"]) == norm(name)  # noqa: E731
    in_area = lambda r: lo <= r["a"] <= hi  # noqa: E731
    mine_all = [r for r in trades if is_me(r)]
    if not mine_all:
        names = sorted({r["apt"] for r in trades if r["dong"] == dong})
        sys.exit(f"'{name}' 거래 없음. {dong} 단지명 후보: {', '.join(names)}")
    cancelled = sum(r["cancel"] for r in mine_all)
    mine = sorted([r for r in mine_all if not r["cancel"] and in_area(r)], key=lambda r: (r["ym"], r["d"]))
    if not mine:
        has = {}
        for r in trades:
            if r["dong"] == dong and not r["cancel"] and in_area(r):
                has.setdefault(r["apt"], [r["built"], 0])[1] += 1
        lst = ", ".join(f"{k}({v[0]}/{v[1]}건)" for k, v in sorted(has.items(), key=lambda x: -x[1][1]))
        sys.exit(f"{lo}~{hi}㎡ 거래 없음 (면적 범위를 --area 로 바꿔 보세요). {dong}에서 이 면적 거래 있는 단지: {lst}")

    yms = months_back(12 * years, today)
    by = {}
    for r in mine:
        by.setdefault(r["ym"], []).append(r["p"])
    monthly = [[ym, med(by[ym]), len(by[ym])] for ym in yms if ym in by]
    top = max(mine, key=lambda r: (r["p"], r["ym"], r["d"]))
    last6, last12, last13 = set(yms[-6:]), set(yms[-12:]), yms[-13:]

    my_rent = [r for r in rents if is_me(r) and r["ym"] in last12]
    jeon = [r for r in my_rent if r["mon"] == 0 and in_area(r)]
    jby = {}
    for r in jeon:
        jby.setdefault(r["ym"], []).append(r["dep"])
    jm = [[ym, med(jby[ym]), len(jby[ym])] for ym in last13 if ym in jby]
    j6 = [r["dep"] for r in jeon if r["ym"] in last6]
    s6 = [r["p"] for r in mine if r["ym"] in last6]

    near = {}
    for r in trades:
        if r["dong"] == dong and not r["cancel"] and in_area(r) and r["ym"] in last12:
            near.setdefault(r["apt"], {"p": [], "b": r["built"]})["p"].append(r["p"])
    nearL = sorted([[k, med(v["p"]), len(v["p"]), v["b"]] for k, v in near.items() if len(v["p"]) >= 3],
                   key=lambda x: -x[1])
    for x in nearL:  # 내 단지는 API 표기 대신 입력한 이름으로 통일
        if norm(x[0]) == norm(name):
            x[0] = name

    area_mode = statistics.mode(round(r["a"]) for r in mine)
    return {"name": name, "addr": addr, "built": mine[-1]["built"], "area": f"{area_mode}㎡",
            "source": "국토교통부 실거래가(공공데이터포털 API), 계약일 기준, 해제 거래 제외",
            "asof": today.isoformat(), "n": len(mine), "cancelled": cancelled, "monthly": monthly,
            "max": {"ym": top["ym"], "d": top["d"], "a": top["a"], "p": top["p"], "f": top["f"]},
            "recent": [{k: r[k] for k in ("ym", "d", "a", "p", "f")} for r in mine[-5:]],
            "pts": [[r["ym"] + str(r["d"]).zfill(2), r["p"]] for r in mine],  # 개별 실거래 (그래프 점)
            **avg10(mine),  # 기본 가격 지표: 같은 평형 최근 거래 10건 평균 (2026-12-08~)
            "jeonN": len([r for r in my_rent if r["mon"] == 0]), "wolseN": len([r for r in my_rent if r["mon"] > 0]),
            "jm": jm, "jeonMed6": med(j6), "saleMed6": med(s6), "nJ6": len(j6), "nS6": len(s6),
            "renew": sum(r["renew"] for r in my_rent), "nearL": nearL,
            # 같은 동 최근 4개월 전 평형 실거래 (단지 비교 페이지용): [단지, 입주, 전용㎡, 가격, 계약일, 층]
            "dongRecent": [[r["apt"], r["built"], r["a"], r["p"], r["ym"] + str(r["d"]).zfill(2), r["f"]]
                           for r in trades if r["dong"] == dong and not r["cancel"] and r["ym"] in set(yms[-4:])],
            # 구(lawd) 전체 같은 면적대 단지별 월별 [건수, 합계] — 저평가 스크리닝용
            "lawdArea": lawd_area(trades, in_area),
            # 구 전체 같은 면적대 개별 거래 [단지키, 계약일, 가격, 층, 직거래(1/0)] — 최근가·최고가 산정용
            "lawdTrades": [[f'{r["dong"]}|{r["apt"]}|{r["built"]}', r["ym"] + str(r["d"]).zfill(2), r["p"], r["f"],
                            int(r["direct"])]
                           for r in trades if not r["cancel"] and in_area(r)],
            **extras(trades, mine, mine_all, top, yms, dong, name, norm)}


def lawd_area(trades, in_area):
    out = {}
    for r in trades:
        if r["cancel"] or not in_area(r):
            continue
        k = f'{r["dong"]}|{r["apt"]}|{r["built"]}'
        m = out.setdefault(k, {})
        c = m.setdefault(r["ym"], [0, 0, 0])
        c[0] += 1; c[1] += r["p"]; c[2] = max(c[2], r["p"])
    return out


def extras(trades, mine, mine_all, top, yms, dong, name, norm_) -> dict:
    """주력 평형, 최고가 대비, 위치 식별값, 같은 동 단지별 1년 거래 수(전 평형)"""
    last60, last12, last3 = set(yms[-60:]), set(yms[-12:]), set(yms[-3:])
    ok_all = [r for r in mine_all if not r["cancel"]]
    five = [r for r in ok_all if r["ym"] in last60]
    mix = {}
    for r in five:
        mix[int(r["a"])] = mix.get(int(r["a"]), 0) + 1  # 84.5·84.9 → 84 (같은 평형의 A/B타입)
    tot = sum(mix.values()) or 1
    area_mix = sorted([[a, c, c / tot * 100] for a, c in mix.items()], key=lambda x: -x[1])
    rec = [r["p"] for r in mine if r["ym"] in last3] or [mine[-1]["p"]]
    now = med(rec)
    common = lambda k: statistics.mode([r[k] for r in ok_all if r.get(k)] or [""])  # noqa: E731
    dong12 = {}
    for r in trades:
        if r["dong"] == dong and not r["cancel"] and r["ym"] in last12:
            k = name if norm_(r["apt"]) == norm_(name) else r["apt"]
            dong12[k] = dong12.get(k, 0) + 1
    info = {}  # 같은 동 단지별 입주연도·최근 1년 ㎡당 가격 (회전율 해설용)
    for r in trades:
        if r["dong"] == dong and not r["cancel"] and r["ym"] in last12 and r["a"] > 0:
            k = name if norm_(r["apt"]) == norm_(name) else r["apt"]
            v = info.setdefault(k, {"built": r["built"], "ppa": [], "a": []})
            v["ppa"].append(r["p"] / r["a"])
            v["a"].append(r["a"])
    dong_info = {k: {"built": v["built"], "ppa": med(v["ppa"]), "a": med(v["a"])} for k, v in info.items()}
    return {"areaMix": area_mix, "n5": len(five), "now3": now, "nowVsMax": now / top["p"] * 100,
            "loc": {"sgg": common("sgg"), "umd": common("umd"), "jibun": common("jibun")},
            "dong12": dong12, "dongInfo": dong_info}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lawd", required=True, help="시군구 5자리 (영통구 41117)")
    ap.add_argument("--dong", required=True, help="법정동 이름 (이의동)")
    ap.add_argument("--apt", required=True, help="단지명 (API 표기, 띄어쓰기 무시)")
    ap.add_argument("--addr", help="표시 주소 (기본: 경기도 ... 동)")
    ap.add_argument("--area", default="80-86", help="전용면적 범위 ㎡ (기본 80-86)")
    ap.add_argument("--years", type=int, default=7)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    today = dt.date.today()
    lo, hi = map(float, a.area.split("-"))
    yms = months_back(12 * a.years, today)
    fresh = set(yms[-3:])
    trades, rents = [], []
    for i, ym in enumerate(yms):
        trades += [trade_row(x) for x in fetch("trade", a.lawd, ym, ym in fresh)]
        if ym in yms[-13:]:
            rents += [rent_row(x) for x in fetch("rent", a.lawd, ym, ym in fresh)]
        print(f"\r수집 {i + 1}/{len(yms)} {ym}", end="", flush=True)
    print()
    addr = a.addr or f"{SIDO.get(a.lawd[:2], '')} {a.dong}".strip()
    d = build(trades, rents, a.apt, a.dong, addr, lo, hi, today, a.years)
    # 분양권·입주권 (최근 5년) — 매매 자료와 섞지 않고 별도 필드로 보관, 실패해도 카드 제작은 계속
    silv, d["silvNote"] = [], ""
    try:
        for ym in yms[-60:]:
            silv += [silv_row(x) for x in fetch("silv", a.lawd, ym, ym in fresh)]
    except (RuntimeError, SystemExit) as e:
        d["silvNote"] = f"분양권 자료 못 받음: {e}"
        print(d["silvNote"])
    # [단지키, 계약일, 가격, 층, 구분(분양권/입주권), 직거래(1/0)]
    d["silvTrades"] = [[f'{r["dong"]}|{r["apt"]}|', r["ym"] + r["d"], r["p"], r["f"], r["gbn"], int(r["direct"])]
                       for r in silv if not r["cancel"] and lo <= r["a"] <= hi]
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(f"{d['name']}: 매매 {d['n']}건(해제 {d['cancelled']}) · 최고 {d['max']['p'] / 10000:.1f}억 "
          f"({d['max']['ym']}) · 전월세 {d['jeonN'] + d['wolseN']}건 · 주변 {len(d['nearL'])}단지 "
          f"· 분양권·입주권 {len(d['silvTrades'])}건 → {out}")


if __name__ == "__main__":
    main()
