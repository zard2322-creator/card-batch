"""apt_fetch.py 결과 JSON에 부가 정보를 더한다 (각 항목은 실패해도 건너뜀).

python apt_extra.py apt_data/latest.json [--structure "3룸 2욕실 · 판상형"]

- peers   : 수도권 실거래로 '고점 당시 같은 가격' / '지금 비슷한 가격' 단지 (DATA_GO_KR_KEY)
- geo     : 단지 좌표 (공공데이터 상가 좌표 → OSM → 카카오 순)
- schools : 가장 가까운 초·중학교 직선거리(apt_data/schools_capital.csv) + 학교알리미 학급수·학생수 (SCHOOLINFO_KEY)
- stores  : 반경 500m 상가 업종별 수 (소상공인 상가정보, DATA_GO_KR_KEY)
- turnover: 같은 동 단지별 세대수 대비 최근 1년 거래 비율 (공동주택 단지목록·기본정보, DATA_GO_KR_KEY)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import pathlib
import time
import traceback

import requests

import apt_fetch as af

ROOT = pathlib.Path(__file__).resolve().parent
BAND = (80, 86)

# 수도권 시군구 (화성시는 2026.2 일반구 신설 → 옛 코드 41590과 새 코드 모두 조회, 부천도 같은 방식)
SGG = {
    "11110": "서울 종로구", "11140": "서울 중구", "11170": "서울 용산구", "11200": "서울 성동구",
    "11215": "서울 광진구", "11230": "서울 동대문구", "11260": "서울 중랑구", "11290": "서울 성북구",
    "11305": "서울 강북구", "11320": "서울 도봉구", "11350": "서울 노원구", "11380": "서울 은평구",
    "11410": "서울 서대문구", "11440": "서울 마포구", "11470": "서울 양천구", "11500": "서울 강서구",
    "11530": "서울 구로구", "11545": "서울 금천구", "11560": "서울 영등포구", "11590": "서울 동작구",
    "11620": "서울 관악구", "11650": "서울 서초구", "11680": "서울 강남구", "11710": "서울 송파구",
    "11740": "서울 강동구",
    "28110": "인천 중구", "28140": "인천 동구", "28177": "인천 미추홀구", "28185": "인천 연수구",
    "28200": "인천 남동구", "28237": "인천 부평구", "28245": "인천 계양구", "28260": "인천 서구",
    "41111": "수원 장안구", "41113": "수원 권선구", "41115": "수원 팔달구", "41117": "수원 영통구",
    "41131": "성남 수정구", "41133": "성남 중원구", "41135": "성남 분당구", "41150": "의정부",
    "41171": "안양 만안구", "41173": "안양 동안구", "41190": "부천", "41192": "부천 원미구",
    "41194": "부천 소사구", "41196": "부천 오정구", "41210": "광명", "41220": "평택",
    "41271": "안산 상록구", "41273": "안산 단원구", "41281": "고양 덕양구", "41285": "고양 일산동구",
    "41287": "고양 일산서구", "41290": "과천", "41310": "구리", "41360": "남양주", "41370": "오산",
    "41390": "시흥", "41410": "군포", "41430": "의왕", "41450": "하남", "41461": "용인 처인구",
    "41463": "용인 기흥구", "41465": "용인 수지구", "41480": "파주", "41500": "이천", "41570": "김포",
    "41590": "화성", "41591": "화성 만세구", "41593": "화성 효행구", "41595": "화성 병점구",
    "41597": "화성 동탄구", "41610": "광주", "41630": "양주",
}


def log(*a):
    """자세한 기록(주변 단지·좌표 등)은 결과 파일(비공개 저장소로 보관)에만 남기고,
    공개 실행 기록에는 실패·재시도 줄만 찍는다"""
    line = " ".join(str(x) for x in a)
    d = pathlib.Path(os.getenv("RESULT_DIR") or "insta_apt_out")
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "extra_log.txt", "a", encoding="utf-8") as f:
        f.write(line + "\n")
    if any(w in line for w in ("실패", "오류", "건너뜀", "재시도", "빈 응답")):
        print("[extra]", line, flush=True)


def safe(fn):
    def run(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:  # noqa: BLE001
            log(f"{fn.__name__} 건너뜀: {e}")
            traceback.print_exc(limit=2)
            return None
    return run


def shift(ym: str, k: int) -> str:
    y, m = int(ym[:4]), int(ym[4:]) + k
    while m < 1:
        y, m = y - 1, m + 12
    while m > 12:
        y, m = y + 1, m - 12
    return f"{y}{m:02d}"


def peak_ym(d) -> tuple[str, float]:
    """가장 큰 하락 직전 고점 (insta_apt.drawdown과 같은 기준: 거래 2건 이상 달)"""
    s = [(ym, p) for ym, p, n in d["monthly"] if n >= 2]
    pk, best = s[0], (0, s[0])
    for ym, p in s:
        if p > pk[1]:
            pk = (ym, p)
        if p / pk[1] - 1 < best[0]:
            best = (p / pk[1] - 1, pk)
    return best[1]


# ---------- 수도권 비교 ----------
@safe
def peers(d, today):
    me = af.norm(d["name"])
    pym, pprice = peak_ym(d)
    pk_win = [shift(pym, -1), pym, shift(pym, 1)]
    now_win = af.months_back(6, today)
    fresh = set(af.months_back(3, today))
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def get(code, ym):
        try:
            return code, ym, af.fetch("trade", code, ym, ym in fresh)
        except Exception as e:  # noqa: BLE001  (없는 코드 등)
            log(f"{code} {ym} 실패: {e}")
            return code, ym, []

    jobs = [(c, ym) for c in SGG for ym in pk_win + now_win]
    by, done = {}, 0
    with ThreadPoolExecutor(max_workers=8) as ex:  # 호출당 3~4초라 병렬로
        for fut in as_completed([ex.submit(get, c, ym) for c, ym in jobs]):
            code, ym, rows = fut.result()
            for it in rows:
                r = af.trade_row(it)
                if r["cancel"] or not BAND[0] <= r["a"] <= BAND[1]:
                    continue
                k = (code, r["dong"], af.norm(r["apt"]))
                e = by.setdefault(k, {"name": r["apt"], "built": r["built"], "pk": [], "now": []})
                (e["pk"] if ym in pk_win else e["now"]).append(r["p"])
            done += 1
            if done % 50 == 0 or done == len(jobs):
                log(f"수도권 {done}/{len(jobs)}")
    region = lambda k: f"{SGG[k[0]].split(' ')[-1]} {k[1]}"  # noqa: E731
    now_me = d["saleMed6"] or d["now3"]

    def pick(cands, key, n):
        out, seen = [], {}
        for k, e in sorted(cands, key=key):
            if seen.get(k[0], 0) >= 2:
                continue
            seen[k[0]] = seen.get(k[0], 0) + 1
            out.append((k, e))
            if len(out) >= n:
                break
        return out

    then = [(k, e) for k, e in by.items() if k[2] != me and len(e["pk"]) >= 2 and len(e["now"]) >= 2
            and abs(af.med(e["pk"]) / pprice - 1) <= 0.05]
    then = pick(then, lambda x: abs(af.med(x[1]["pk"]) / pprice - 1), 6)
    near = [(k, e) for k, e in by.items() if k[2] != me and len(e["now"]) >= 3
            and abs(af.med(e["now"]) / now_me - 1) <= 0.05]
    near = pick(near, lambda x: abs(af.med(x[1]["now"]) / now_me - 1), 8)
    return {
        "peakYm": pym, "peakP": pprice, "nowP": now_me,
        "then": [{"name": e["name"], "region": region(k), "built": e["built"], "pk": af.med(e["pk"]),
                  "now": af.med(e["now"]), "n": len(e["now"])} for k, e in then],
        "near": [{"name": e["name"], "region": region(k), "built": e["built"], "now": af.med(e["now"]),
                  "n": len(e["now"])} for k, e in near],
    }


# ---------- 좌표 ----------
def _kakao(d):
    key = os.getenv("KAKAO_REST_KEY", "").strip()
    if not key:
        raise RuntimeError("KAKAO_REST_KEY 없음")
    h = {"Authorization": f"KakaoAK {key}"}
    dong = d["addr"].split()[-1]
    r = requests.get("https://dapi.kakao.com/v2/local/search/keyword.json", headers=h, timeout=15,
                     params={"query": f"{dong} {d['name']}", "size": 5})
    if r.status_code != 200:
        raise RuntimeError(f"카카오 {r.status_code}: {r.text[:200]} (키 길이 {len(key)}자, REST 키는 보통 32자)")
    docs = r.json().get("documents", [])
    docs.sort(key=lambda x: "아파트" not in x.get("category_name", ""))
    if not docs:
        raise RuntimeError("카카오 검색 결과 없음")
    return {"lat": float(docs[0]["y"]), "lon": float(docs[0]["x"]), "label": docs[0].get("place_name", ""),
            "src": "kakao"}


def _osm(d):
    """키 없이 쓰는 OpenStreetMap 지오코더 (초당 1회 이하, User-Agent 필수)"""
    h = {"User-Agent": "apt-cards/1.0"}
    dong = d["addr"].split()[-1]
    qs = [f"{d['name']} {dong}", f"{d['addr']} {d['loc'].get('jibun', '')}".strip()]
    for q in qs:
        r = requests.get("https://nominatim.openstreetmap.org/search", headers=h, timeout=20,
                         params={"q": q, "format": "jsonv2", "countrycodes": "kr", "limit": 3})
        time.sleep(1.1)
        js = r.json() if r.status_code == 200 else []
        log(f"OSM '{q}': {[(x.get('name'), x.get('type')) for x in js]}")
        if js:
            return {"lat": float(js[0]["lat"]), "lon": float(js[0]["lon"]), "label": js[0].get("display_name", "")[:60],
                    "src": "osm"}
    raise RuntimeError("OSM 검색 결과 없음")


def _stores_geo(d):
    """키 없이(공공데이터 키만으로) 단지 위치 찾기: 같은 법정동 상가 중 단지 지번·건물명이 맞는 곳의 좌표 중앙값.
    단지 안 상가·어린이집·학원·관리동이 단지와 같은 지번으로 등록돼 있는 점을 이용한다."""
    loc = d["loc"]
    if not (loc.get("sgg") and loc.get("umd")):
        raise RuntimeError("법정동 코드 없음")
    ldong = f"{loc['sgg']}{loc['umd']}".ljust(10, "0")[:10]
    jb = (loc.get("jibun") or "").strip()
    main_no, sub_no = (jb.split("-") + ["0"])[:2] if jb else ("", "")
    name = af.norm(d["name"])
    url = "https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInDong"
    hit_j, hit_n, seen = [], [], 0

    def scan(div, key, pages):
        nonlocal seen
        for page in range(1, pages + 1):
            for attempt in range(4):  # 공공데이터 서버가 가끔 늦게 답해서 몇 번 다시 시도
                try:
                    r = requests.get(url, timeout=60, params={"serviceKey": af._key(), "pageNo": page,
                                                              "numOfRows": 1000, "divId": div, "key": key,
                                                              "type": "json"})
                    break
                except requests.RequestException as e:
                    log(f"상가({div}) {page}쪽 재시도 {attempt + 1}: {e}")
                    time.sleep(3 * (attempt + 1))
            else:
                return
            try:
                js = r.json()
            except ValueError:
                log(f"상가({div}) 응답 오류: {r.text[:200]}")
                return
            body = js.get("body") or {}
            items = body.get("items") or []
            if not items:
                log(f"상가({div}={key}) 빈 응답: {json.dumps(js.get('header') or js, ensure_ascii=False)[:200]}")
                return
            for it in items:
                if str(it.get("ldongCd") or "")[:10] != ldong:  # 시군구 단위로 받았을 때 같은 법정동만
                    continue
                seen += 1
                try:
                    xy = (float(it["lon"]), float(it["lat"]))
                except (KeyError, TypeError, ValueError):
                    continue
                bn = af.norm(it.get("bldNm") or "")
                slno = str(it.get("lnoSlno") or "").strip() or "0"
                if main_no and str(it.get("lnoMnno") or "").strip() == main_no and slno == sub_no:
                    hit_j.append(xy)
                elif bn and len(bn) >= 3 and (bn in name or name in bn):
                    hit_n.append(xy)
            if page * 1000 >= int(body.get("totalCount") or 0):
                return
            time.sleep(0.2)

    scan("signguCd", loc["sgg"], 40)  # 법정동 단위 조회는 지원하지 않아 시군구로 받아 같은 동만 거른다
    total = seen
    hits = hit_j or hit_n
    log(f"상가 좌표로 위치 찾기 {ldong} 지번 {jb}: 상가 {total}곳 중 지번 일치 {len(hit_j)} · 건물명 일치 {len(hit_n)}")
    if not hits:
        raise RuntimeError("단지 지번·건물명과 맞는 상가 없음")
    lon = sorted(x for x, _ in hits)[len(hits) // 2]
    lat = sorted(y for _, y in hits)[len(hits) // 2]
    return {"lat": lat, "lon": lon, "label": f"{d['name']} (단지 내 상가 {len(hits)}곳 기준)", "src": "stores"}


@safe
def geocode(d):
    """단지 내 상가 좌표(공공데이터) → OpenStreetMap → 카카오(마지막 수단) 순서로 시도.
    카카오 로컬 API는 결과 저장을 제한하므로, 공공데이터로 못 찾을 때만 쓴다."""
    for fn, nm in ((_stores_geo, "상가 좌표"), (_osm, "OSM"), (_kakao, "카카오")):
        try:
            g = fn(d)
            log(f"위치: {nm} → {g['lat']:.5f}, {g['lon']:.5f} ({g.get('label', '')})")
            return g
        except Exception as e:  # noqa: BLE001
            log(f"{nm} 실패: {e}")
    raise RuntimeError("단지 위치를 찾지 못함")


def haversine(a, b, c, e):
    r = 6371000
    p1, p2 = math.radians(a), math.radians(c)
    dp, dl = p2 - p1, math.radians(e - b)
    return 2 * r * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))


# ---------- 학교 ----------
def schoolinfo(kind: str, sido: str, sgg: str) -> dict:
    """학교알리미 학년별·학급별 학생수(apiType 09), 시군구 단위 (올해 없으면 작년)"""
    key = os.getenv("SCHOOLINFO_KEY", "").strip()
    if not key:
        raise RuntimeError("SCHOOLINFO_KEY 없음")
    y = dt.date.today().year
    for yr in (y, y - 1):
        r = requests.get("https://www.schoolinfo.go.kr/openApi.do", timeout=60,
                         params={"apiKey": key, "apiType": "09", "pbanYr": yr, "schulKndCode": kind,
                                 "sidoCode": sido, "sggCode": sgg})
        js = r.json()
        rows = js.get("list") or []
        if rows:
            log(f"학교알리미 {kind} {sgg} {yr}: {len(rows)}개교")
            return {"yr": yr, "rows": rows}
        log(f"학교알리미 {kind} {sgg} {yr}: {js.get('resultMsg')}")
    return {"yr": None, "rows": []}


def school_rows():
    """apt_data/ 안의 '전국초중등학교위치표준데이터' CSV (파일명 무관, 학교급구분·위도·경도 열이 있는 파일)"""
    for path in sorted((ROOT / "apt_data").glob("*.csv")):
        for enc in ("utf-8-sig", "cp949"):
            try:
                with path.open(encoding=enc) as f:
                    rows = list(csv.DictReader(f))
            except UnicodeDecodeError:
                continue
            if rows and {"학교급구분", "위도", "경도", "학교명"} <= set(rows[0]):
                log(f"학교 위치: {path.name} {len(rows)}곳")
                return [r for r in rows if r["학교급구분"] in ("초등학교", "중학교") and r["위도"] and r["경도"]]
            break
    raise RuntimeError("apt_data/에 학교 위치 CSV가 없음")


@safe
def schools(geo, sgg0):
    rows = school_rows()
    out = {}
    for kind, label, code in (("초등학교", "elem", "02"), ("중학교", "mid", "03")):
        cand = sorted(((haversine(geo["lat"], geo["lon"], float(r["위도"]), float(r["경도"])), r)
                       for r in rows if r["학교급구분"] == kind), key=lambda x: x[0])[:2]
        cache = {}

        def lookup(r):
            """학교 주소의 시군구(없으면 단지 시군구)로 학교알리미 조회, 학교코드→이름 순으로 매칭"""
            addr = r.get("소재지도로명주소") or r.get("소재지지번주소") or ""
            codes = [c for c, nm in SGG.items() if all(t.rstrip("시") in addr for t in nm.split())] or [sgg0]
            for c in dict.fromkeys(codes + [sgg0]):
                if c not in cache:
                    try:
                        cache[c] = schoolinfo(code, c[:2], c)
                    except Exception as e:  # noqa: BLE001
                        log(f"학교알리미 {c} 건너뜀: {e}")
                        cache[c] = {"yr": None, "rows": []}
                rows_ = cache[c]["rows"]
                x = next((y for y in rows_ if y.get("SCHUL_CODE") == r.get("학교ID")), None) or \
                    next((y for y in rows_ if y.get("SCHUL_NM") == r["학교명"]), None)
                if x:
                    return x, cache[c]["yr"]
            return None, None

        lst = []
        for dist, r in cand:
            x, yr = lookup(r)
            num = lambda k: float(x[k]) if x and str(x.get(k, "")).replace(".", "", 1).isdigit() else None  # noqa: E731
            lst.append({"name": r["학교명"], "m": round(dist), "classes": num("COL_C_SUM"),
                        "students": num("COL_S_SUM"), "perClass": num("COL_SUM"),
                        "g1": num("COL_S1"), "yr": yr if x else None})
        out[label] = lst
    return out


# ---------- 상가 ----------
GROUPS = [("학원·교습", ("학원", "교습", "교육")), ("병원·의원", ("의원", "병원", "치과", "한의")),
          ("약국", ("약국",)), ("카페", ("카페", "커피")), ("편의점·마트", ("편의점", "슈퍼", "마트")),
          ("음식점", ("음식", "식당", "한식", "중식", "일식", "양식", "분식", "치킨", "제과", "패스트")),
          ("미용·뷰티", ("미용", "네일", "피부")), ("운동", ("헬스", "요가", "필라테스", "태권", "수영", "스포츠"))]


@safe
def stores(geo):
    url = "https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInRadius"
    items, page = [], 1
    while True:
        r = requests.get(url, timeout=30, params={"serviceKey": af._key(), "pageNo": page, "numOfRows": 1000,
                                                  "radius": 500, "cx": geo["lon"], "cy": geo["lat"], "type": "json"})
        try:
            js = r.json()
        except ValueError:
            raise RuntimeError(f"상가정보 응답 오류: {r.text[:200]}")
        body = js.get("body") or {}
        got = body.get("items") or []
        items += got
        if not got or len(items) >= int(body.get("totalCount") or 0):
            break
        page += 1
        time.sleep(0.2)
    cnt = {g: 0 for g, _ in GROUPS}
    pts = []  # 상가 좌표 (지도 점) — 소수 5자리(약 1m), 업종 묶음 이름
    for it in items:
        txt = " ".join(str(it.get(k, "")) for k in ("indsLclsNm", "indsMclsNm", "indsSclsNm"))
        grp = ""
        for g, kws in GROUPS:
            if any(k in txt for k in kws):
                cnt[g] += 1
                grp = g
                break
        try:
            pts.append([round(float(it["lon"]), 5), round(float(it["lat"]), 5), grp])
        except (KeyError, TypeError, ValueError):
            pass
    return {"total": len(items), "groups": sorted(cnt.items(), key=lambda x: -x[1]), "radius": 500, "pts": pts}


# ---------- 세대수·회전율 ----------
def _jget(url, params):
    r = requests.get(url, timeout=30, params={"serviceKey": af._key(), "_type": "json", **params})
    try:
        js = r.json()
    except ValueError:
        raise RuntimeError(f"응답 오류: {r.text[:200]}")
    body = (js.get("response") or js).get("body") or {}
    items = body.get("items")
    if items is None:
        items = body.get("item")
    if isinstance(items, dict) and "item" in items:
        items = items["item"]
    if isinstance(items, dict):
        items = [items]
    if not items:
        hd = (js.get("response") or js).get("header") or {}
        log(f"{url.rsplit('/', 1)[-1]} 빈 응답: {hd.get('resultCode')} {hd.get('resultMsg')} / "
            f"{json.dumps(js, ensure_ascii=False)[:400]}")
    return items or []


@safe
def turnover(d):
    loc = d["loc"]
    if not (loc.get("sgg") and loc.get("umd")):
        raise RuntimeError("법정동 코드 없음")
    bjd = f"{loc['sgg']}{loc['umd']}".ljust(10, "0")[:10]
    lst = []
    for svc in ("AptListService4/getLegaldongAptList4", "AptListService3/getLegaldongAptList3"):
        try:
            lst = _jget(f"https://apis.data.go.kr/1613000/{svc}", {"bjdCode": bjd, "numOfRows": 200, "pageNo": 1})
            if lst:
                break
        except Exception as e:  # noqa: BLE001
            log(f"{svc} 실패: {e}")
    log(f"공동주택 단지목록 {bjd}: {len(lst)}곳 {[it.get('kaptName') for it in lst][:15]}")
    out = []
    names = {af.norm(k): k for k in d["dong12"]}

    def match(kname):
        """K-apt 단지명('광교자연앤힐스테이트')과 실거래 단지명('자연앤힐스테이트')을 느슨하게 맞춤"""
        n = af.norm(kname)
        if n in names:
            return names[n]
        cands = [k for nk, k in names.items() if len(nk) >= 4 and (nk in n or n in nk)]
        return max(cands, key=len) if cands else None

    for it in lst:
        k = match(it.get("kaptName", ""))
        if not k:
            continue
        hh = None
        for svc in ("AptBasisInfoServiceV5/getAphusBassInfoV5", "AptBasisInfoServiceV4/getAphusBassInfoV4",
                    "AptBasisInfoServiceV3/getAphusBassInfoV3"):
            try:
                info = _jget(f"https://apis.data.go.kr/1613000/{svc}", {"kaptCode": it["kaptCode"]})
                hh = int(float((info[0] if info else {}).get("kaptdaCnt") or 0)) or None
                if hh:
                    break
            except Exception as e:  # noqa: BLE001
                log(f"{svc} 실패: {e}")
        if hh:
            out.append({"name": k, "hh": hh, "n12": d["dong12"][k], "rate": d["dong12"][k] / hh * 100})
        time.sleep(0.2)
    if not out:
        raise RuntimeError(f"세대수를 찾은 단지 없음 (실거래 단지명: {list(d['dong12'])[:10]})")
    return sorted(out, key=lambda x: -x["rate"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--structure", default="")
    ap.add_argument("--skip", default="", help="건너뛸 항목 (예: peers,stores)")
    a = ap.parse_args()
    p = pathlib.Path(a.data)
    d = json.loads(p.read_text(encoding="utf-8"))
    skip = set(filter(None, a.skip.split(",")))
    today = dt.date.today()
    if a.structure.strip():
        d["structure"] = a.structure.strip()
    if "peers" not in skip:
        d["peers"] = peers(d, today)
    geo = None if "geo" in skip else geocode(d)
    d["geo"] = geo
    if geo:
        if "schools" not in skip:
            d["schools"] = schools(geo, d["loc"].get("sgg") or "41117")
        if "stores" not in skip:
            d["stores"] = stores(geo)
    if "turnover" not in skip:
        d["turnover"] = turnover(d)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    log("완료:", {k: bool(d.get(k)) for k in ("peers", "geo", "schools", "stores", "turnover")})


if __name__ == "__main__":
    main()
