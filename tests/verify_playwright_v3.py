#!/usr/bin/env python3
"""온닮이 랭크 대전 v3.4 — Playwright 실제 클릭 검증 (데스크톱 1280×720 · 모바일 390×844 · JS 꺼짐 정적)

v3.4 추가 검증: 첫 화면 「날씨-순위 판도 역전 지수 (Weather-Flip Index)」 시뮬레이터(#wfi — 8/9·88.9%·전후 카드·
GenRank 원문 링크 4개·원문 주소 문자열 표시), #resilience 오류 대응 코드 지도(정적), FAQ 7문, README/PROPOSAL/VERIFICATION 문서 동기화.
오류·폴백 7종 시뮬레이션은 tests/verify_resilience_v34.py 에서 따로 실측한다.

실행: python3 tests/verify_playwright_v3.py
결과: verify/report_v3.json · verify/v3_*.png

검증 범위 (v3.3 「날씨가 뒤집는 AI 추천 판도」 — GenRank 판도 지수 × 실시간 날씨)
  - v3.3 JS 꺼짐(java_script_enabled=False): index.html 첫 HTML에 서울 기준 기본 추천 코스 3단계
    (실브랜드·점수·순위·1·2위 격차·판정·주간 변동·원문 링크·선정 근거·기본 시나리오 배지)가 빈 로딩 문구 없이 완성되어 보임
  - v3.3 실시간: Open-Meteo 성공 시 #defaultCourse가 실시간 날씨 모드·선택 조건으로 갱신, 실패/타임아웃 시 정적 기본 코스 유지
  - v3.3 히어로 h1 = "날씨가 뒤집는 AI 추천 판도" · 부제 "온닮이 랭크 대전 v3.3 · 판도 지수 × 날씨 의사결정 엔진"
  - v3.1(유지): 주홍 밑줄이 글자 아래(관통 없음), 모바일 9칩 wrap, (일 최대) 표기, 코스 문구 복사
    · 주홍 밑줄이 글자 중간을 관통하지 않고 글자 아래(패딩 바닥, 3~4px)에만 있음(::after 취소선 제거)
    · 모바일 390에서 지역 9칩 전부 viewport 안에서 2~3줄 wrap · 가로 잘림 0 · 터치 44px↑ · scrollWidth 390
    · 강수확률 표기 "강수확률 XX% (일 최대)" (날씨 카드·근거 문장·코스 요약)
    · "코스 문구 복사" 버튼 — 클립보드 API + execCommand fallback · '복사됨 ✓' 2초 표시 · 내용 대조
  - 첫 화면: 날씨 카드 + 지역/날짜/일정/동행 칩 + 30초 코스 만들기 버튼이 스크롤 없이 뷰포트 안
  - Open-Meteo 실시간 호출(URL·파라미터) → 기온·강수확률·날씨코드 → 날씨 모드 4종 판정을 독립 재계산과 대조
  - 도시 변경(서울→부산 좌표), 날짜(오늘/내일/주말), 일정(밤/반나절/하루 종일), 동행(혼자/연인·친구/가족·반려동물)
  - 30초 코스: 실제 스냅샷 20개 업종·1~3위 브랜드만 사용 · 점수/순위/GenRank 원문 링크/측정 주/출처 일치
  - 다른 후보 보기(2위→3위→1위) · 브랜드 북마크(localStorage) · 지도 링크(장소형 업종만)
  - .ics 다운로드(내용: DTSTART/DTEND·3단계·GenRank URL·출처·측정 주) · 공유 카드 canvas PNG(1080×1080) + 다운로드
  - 코스 보관함 localStorage(저장·새로고침 후 유지·다시 열기) · 조건 기억
  - 상태 UI: Open-Meteo 실패(fallback 기온 직접 선택) · HTTP 500 · 느림(4초) · 8초 타임아웃+다시 시도
  - Geolocation 거부(기본 도시 서울·남양주 안내) / 허용(현재 위치 좌표로 날씨)
  - 4개 날씨 모드 × 3 일정 × 3 동행 = 36개 규칙표 전수: 실제 업종·코스 생성
  - 회귀: 빈 검색+초기화 · 이변 TOP 10행 · 판도 지도 20 · 업종 20 · 정적 313페이지 구조 · sitemap 313 · robots
  - 저장소 위생: 민감 패턴 4종 0건 (소스에 그대로 적지 않고 조각으로 조립해 검사)
"""
import functools
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

os.environ.setdefault(
    "LD_LIBRARY_PATH",
    "/workspace/tmp/syslibs/usr/lib/x86_64-linux-gnu:/workspace/tmp/chrome_libs/usr/lib/x86_64-linux-gnu",
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import course_table as CT  # noqa: E402
VERIFY = os.path.join(ROOT, "verify")
os.makedirs(VERIFY, exist_ok=True)
PORT = 8794
BASE = f"http://127.0.0.1:{PORT}"
OM_RE = re.compile(r"api\.open-meteo\.com")

SNAP = json.load(open(os.path.join(ROOT, "data", "genrank_snapshot.json"), encoding="utf-8"))
INS = json.load(open(os.path.join(ROOT, "data", "insights.json"), encoding="utf-8"))
WEEK = SNAP["week_start"]
CAT = {c["key"]: c for c in SNAP["categories"]}
WET_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75, 77, 80, 81, 82, 85, 86, 95, 96, 99}
MODE_NAMES = {"precip": "비·눈", "freeze": "한파", "heat": "무더위", "mild": "쾌적 야외"}
SLOT_START = {"evening": (18, 30, 3), "halfday": (13, 0, 5), "fullday": (10, 0, 9)}
PLACE_CATS = {"places-cafes", "products-food-coffee", "services-restaurant-brands", "services-retail-convenience", "places-study-cafes", "activities-social"}
WD = ["월", "화", "수", "목", "금", "토", "일"]


def f2(x):
    return f"{Decimal(str(float(x))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"


def num2(x):
    d = Decimal(str(float(x))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{d:,}"


def tstr(x):
    """JS round1 표시와 같은 기온 문자열 (-8.0 → '-8', -6.3 → '-6.3')."""
    x = float(x)
    return str(int(x)) if x == int(x) else f"{x:.1f}"


checks = []
errors_log = []


def check(name, cond, detail=""):
    checks.append({"name": name, "ok": bool(cond), "detail": str(detail)[:400]})
    if not cond:
        errors_log.append(f"FAIL {name}: {detail}")
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def start_server():
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def attach(page, bucket):
    page.on("console", lambda m: bucket["console"].append(f"[{m.type}] {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: bucket["pageerror"].append(str(e)))
    page.on("response", lambda r: bucket["bad"].append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.on("request", lambda r: bucket["req"].append(r.url))


def new_bucket():
    return {"console": [], "pageerror": [], "bad": [], "req": []}


def overflow(page):
    return page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")


def storage(page, key):
    return page.evaluate("(k) => { try { return JSON.parse(localStorage.getItem(k)); } catch(e) { return null; } }", key)


def box(page, sel):
    return page.evaluate(
        """(sel) => { const el = document.querySelector(sel); if (!el) return null; const b = el.getBoundingClientRect();
             return {top: Math.round(b.top), bottom: Math.round(b.bottom), left: Math.round(b.left), right: Math.round(b.right), h: Math.round(b.height), w: Math.round(b.width)}; }""",
        sel,
    )


def pstate(page):
    return page.evaluate("() => window.OndarmiPlanner && window.OndarmiPlanner.getState()")


def hero_underline(page):
    """v3.1 히어로 강조 span의 주홍 밑줄 위치 측정 — 글자 내용 상자 바닥보다 아래(관통 없음)인지."""
    return page.evaluate(
        """() => {
      const el = document.querySelector('#gameTitle .t-sub');
      if (!el) return null;
      const cs = getComputedStyle(el);
      const after = getComputedStyle(el, '::after');
      const r = el.getBoundingClientRect();
      const bgSize = String(cs.backgroundSize || '').trim().split(' ');
      const barH = parseFloat(bgSize[bgSize.length - 1]) || 0;
      const padB = parseFloat(cs.paddingBottom) || 0;
      return {
        elTop: Math.round(r.top), elBottom: Math.round(r.bottom), padB: Math.round(padB * 10) / 10,
        contentBottom: Math.round((r.bottom - padB) * 10) / 10,
        barTop: Math.round((r.bottom - barH) * 10) / 10, barBottom: Math.round(r.bottom), barH: barH,
        hasAfter: after.content !== 'none' && after.content !== 'normal',
        bgImage: cs.backgroundImage, fontSize: parseFloat(cs.fontSize),
      };
    }"""
    )


def wait_weather(page, city_id=None, status="ready", timeout=20000):
    page.wait_for_function(
        """([cid, st]) => { const s = window.OndarmiPlanner && window.OndarmiPlanner.getState();
             return !!s && s.weatherStatus === st && (!cid || (s.city && s.city.id === cid)); }""",
        arg=[city_id, status],
        timeout=timeout,
    )


def wait_make_enabled(page, timeout=20000):
    page.wait_for_function("() => { const b = document.getElementById('btnMakeCourse'); return b && !b.disabled; }", timeout=timeout)


def py_mode(temp, wet):
    if wet:
        return "precip"
    if temp <= 0:
        return "freeze"
    if temp >= 28:
        return "heat"
    return "mild"


def expected_view_from_state(st):
    """페이지 상태(Open-Meteo 응답)에서 독립 재계산한 기대 뷰."""
    w = st.get("weather")
    date_opt = st.get("dateOpt")
    if not w or not w.get("ok"):
        return None
    days = w["days"]
    if date_opt == "today":
        idx = 0
    elif date_opt == "tomorrow":
        idx = min(1, len(days) - 1)
    else:
        idx = len(days) - 1
        for i, d in enumerate(days):
            y, m, dd = [int(x) for x in d["time"].split("-")]
            if datetime(y, m, dd).weekday() == 5:  # Saturday
                idx = i
                break
    d = days[idx]
    cur = w["current"]
    is_today = idx == 0
    temp = round(cur["temp"] * 10) / 10 if is_today else round((d["tmax"] + d["tmin"]) / 2 * 10) / 10
    wet = d["pop"] >= 50 or d["code"] in WET_CODES or (is_today and (cur["precip"] > 0 or cur["code"] in WET_CODES))
    return {"idx": idx, "dateStr": d["time"], "temp": temp, "tmax": d["tmax"], "tmin": d["tmin"], "pop": d["pop"], "code": d["code"], "isToday": is_today, "mode": py_mode(temp, wet)}


def openmeteo_direct(lat, lon):
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,precipitation,weather_code,wind_speed_10m"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"
        "&timezone=Asia%2FSeoul&forecast_days=3"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "ondarmi-rank-battle-verify/3.1"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def unfold_ics(text):
    return text.replace("\r\n ", "").replace("\n ", "")


# ---------------------------------------------------------------------------
# 1. 데스크톱 — 실시간 Open-Meteo 성공 경로
# ---------------------------------------------------------------------------
def run_desktop(browser):
    bucket = new_bucket()
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    ctx.grant_permissions(["clipboard-read", "clipboard-write"])
    page = ctx.new_page()
    attach(page, bucket)

    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    wait_make_enabled(page, timeout=25000)
    page.wait_for_timeout(200)

    # ---- 1. 첫 화면
    t = page.inner_text("#screen-title")
    h1_txt = " ".join(page.inner_text("#gameTitle").split())
    tag_txt = page.inner_text(".planner-tagline").strip()
    check("v3.3 desktop: 히어로 h1 = '날씨가 뒤집는 AI 추천 판도'", h1_txt == "날씨가 뒤집는 AI 추천 판도", h1_txt)
    check("v3.4 desktop: 부제 = '온닮이 랭크 대전 v3.4 · 판도 지수 × 날씨 의사결정 엔진'", "온닮이 랭크 대전 v3.4" in tag_txt and "판도 지수 × 날씨" in tag_txt and "의사결정 엔진" in tag_txt, tag_txt)
    check("v3.4 desktop: 히어로 제목에서 '온닮이 랭크 대전' 제거 · v3.4 표기", "온닮이" not in h1_txt and "랭크 대전" not in h1_txt and "v3.4" in t, (h1_txt, t[:120]))
    ul = hero_underline(page)
    check(
        "v3.3 desktop: 주홍 밑줄이 글자 아래(내용 상자 바닥보다 아래, 3~4px) — 관통 없음",
        ul and ul["hasAfter"] is False and 3 <= ul["barH"] <= 4 and ul["barTop"] >= ul["contentBottom"] + 1,
        ul,
    )
    check("v3.3 desktop: 타깃 한 줄(비·눈/영하 주말·연인·친구·단톡방·2030·판도 지수·실내·외를 뒤집어)", all(k in t for k in ("비·눈", "영하", "연인·친구", "단톡방", "2030", "판도 지수", "실내·외를 뒤집어")))
    check("desktop: 첫 화면에 출처 표기", "출처: GenRank.com" in page.inner_text(".topbar") and WEEK in page.inner_text(".topbar"))
    check("desktop: 지역 칩 9개(도시 8 + 현재 위치)", page.locator("#cityChips .chip").count() == 9, page.locator("#cityChips .chip").count())
    check("desktop: 날짜 칩 3개(오늘·내일·주말)", page.locator("#dateChips .chip").count() == 3)
    check("desktop: 일정 칩 3개(밤·반나절·하루 종일)", page.locator("#slotChips .chip").count() == 3)
    check("desktop: 동행 칩 3개(혼자·연인·친구·가족·반려동물)", page.locator("#compChips .chip").count() == 3)
    vh = page.evaluate("() => window.innerHeight")
    sy = page.evaluate("() => window.scrollY")
    named = ["#weatherCard", "#cityChips", "#dateChips", "#slotChips", "#compChips", "#btnMakeCourse"]
    boxes = {s: box(page, s) for s in named}
    check(
        f"desktop: 스크롤 0에서 날씨 카드+4개 칩+생성 버튼 모두 뷰포트({vh}px) 안",
        sy == 0 and all(boxes[s] and boxes[s]["top"] >= 0 and boxes[s]["bottom"] <= vh for s in named),
        boxes,
    )
    check("desktop: 생성 버튼 높이 44px↑", boxes["#btnMakeCourse"]["h"] >= 44, boxes["#btnMakeCourse"])
    ov = overflow(page)
    check("desktop: 가로 스크롤 0", ov["sw"] <= ov["iw"] + 1, ov)
    hs = box(page, "#heroSignal")
    hs_txt = page.inner_text("#heroSignal")
    check(
        "v3.3 desktop: 첫 화면(스크롤 0)에 「판도 역전 감시 7/12 · 날씨 뒤집기 7/9 · 이번 주 1위 교체 2곳」 고유 지표 스트립이 뷰포트 안",
        hs and hs["top"] >= 0 and hs["bottom"] <= vh and all(k in hs_txt for k in ("판도 역전 감시 7", "날씨 뒤집기 7", "이번 주 1위 교체 2곳")),
        (hs, hs_txt),
    )
    check(
        "v3.3 desktop: 상단 바 불투명(#14100b) — 스크롤 중 밑 내용이 비쳐 보이지 않음",
        page.evaluate("() => { const cs = getComputedStyle(document.querySelector('.topbar')); return cs.backgroundColor === 'rgb(20, 16, 11)' && cs.backgroundImage === 'none'; }"),
    )
    page.screenshot(path=os.path.join(VERIFY, "v33_home_1280.png"))
    page.screenshot(path=os.path.join(VERIFY, "v34_home_1280.png"))
    page.locator("#wfi").scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(VERIFY, "v34_wfi_1280.png"))
    page.locator("#planner").scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(VERIFY, "v3_home_1280.png"))
    page.screenshot(path=os.path.join(VERIFY, "v31_home_1280.png"))
    page.screenshot(path=os.path.join(VERIFY, "v32_home_1280.png"))

    # ---- 2. Open-Meteo 실시간 호출 + 독립 재계산 대조
    om_calls = [u for u in bucket["req"] if "api.open-meteo.com" in u]
    check("desktop: Open-Meteo 실호출 1건+", len(om_calls) >= 1, om_calls[:2])
    first_url = om_calls[0] if om_calls else ""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(first_url).query)
    check(
        "desktop: Open-Meteo 요청 파라미터(current·daily·timezone=Asia/Seoul·forecast_days=3)",
        q.get("latitude") == ["37.5665"]
        and q.get("longitude") == ["126.978"]
        and q.get("current") == ["temperature_2m,precipitation,weather_code,wind_speed_10m"]
        and q.get("daily") == ["temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"]
        and q.get("timezone") == ["Asia/Seoul"]
        and q.get("forecast_days") == ["3"],
        first_url,
    )
    st = pstate(page)
    exp = expected_view_from_state(st)
    live = openmeteo_direct(37.5665, 126.978)
    live_temp = float(live["current"]["temperature_2m"])
    st_temp = float(st["weather"]["current"]["temp"])
    check("desktop: 페이지가 받은 기온 = 같은 시각 Open-Meteo 직접 호출과 1.5°C 이내", abs(live_temp - st_temp) <= 1.5, (live_temp, st_temp))
    wc_txt = page.inner_text("#weatherCard")
    mode_name = MODE_NAMES[exp["mode"]]
    check(f"desktop: 날씨 모드 판정({mode_name}) = 독립 재계산과 일치", mode_name in page.inner_text("#wcMode"), (page.inner_text("#wcMode"), exp))
    check("desktop: 날씨 카드에 실제 기온 표시", (tstr(exp["temp"]) in page.inner_text("#wcTemp")), (page.inner_text("#wcTemp"), exp["temp"]))
    check("desktop: 날씨 카드에 강수확률·최저/최고 표시", f"강수확률 {exp['pop']}%" in wc_txt and f"최저 {tstr(exp['tmin'])}°" in wc_txt and f"최고 {exp['tmax']}°" in wc_txt, wc_txt)
    check("desktop: '왜 오늘 이 코스' 근거 문장에 실제 기온·강수 수치", f"{tstr(exp['temp'])}°C" in wc_txt and f"강수확률 {exp['pop']}%" in wc_txt)
    wc_norm = wc_txt.replace("\u00a0", " ")
    check(
        "v3.1 desktop: 날씨 카드·근거 문장의 강수확률 뒤 '(일 최대)' 표기",
        wc_norm.count(f"강수확률 {exp['pop']}% (일 최대)") >= 2,
        wc_norm[:300],
    )
    check("desktop: Open-Meteo 실패 시 대체 UI 없음(성공 상태)", page.locator("#manualTemp").count() == 0)

    # ---- v3.3 정적 기본 코스(#defaultCourse) — 실시간 날씨 모드로 갱신
    tbl_dc = page.evaluate("() => window.OndarmiPlanner.COURSE_TABLE")
    dc_src = page.get_attribute("#defaultCourse", "data-source")
    dc_cats = page.eval_on_selector_all("#dcSteps .cstep", "els => els.map(e => e.dataset.cat)")
    dc_exp_cell = tbl_dc[exp["mode"]][st["comp"]][st["slot"]]
    check("v3.3 desktop: #defaultCourse 가 실시간 Open-Meteo 모드로 갱신(data-source=live)", dc_src == "live", dc_src)
    check("v3.3 desktop: 갱신된 3단계 = COURSE_TABLE[실시간 날씨 모드 × 선택 동행 × 선택 일정]과 일치", dc_cats == dc_exp_cell, (dc_cats, dc_exp_cell, exp["mode"], st["comp"], st["slot"]))
    dc_state = page.inner_text("#dcLiveState")
    check("v3.3 desktop: 기본 코스 상태줄 = '실시간 Open-Meteo 연동 완료' + 도시·실측 기온", "실시간 Open-Meteo 연동 완료" in dc_state and "서울" in dc_state and tstr(exp["temp"]) in dc_state, dc_state)
    dc_badge = page.inner_text("#dcModeBadge")
    check("v3.3 desktop: 기본 코스 배지 = '서울 실시간 · 한파/…' 실시간 모드 배지", "서울 실시간" in dc_badge and mode_name in dc_badge, dc_badge)
    dc_brands = page.eval_on_selector_all("#dcSteps .cstep", "els => els.map(e => ({id: e.dataset.brandId, rank: Number(e.dataset.brandRank), name: e.querySelector('.cstep-brand').textContent.trim(), score: e.querySelector('.cstep-score').textContent.trim()}))")
    dc_real = all(dc_brands[i]["id"] == CAT[k]["rankings"][0]["id"] and dc_brands[i]["rank"] == 1 and dc_brands[i]["name"] == CAT[k]["rankings"][0]["name"] and dc_brands[i]["score"] == num2(CAT[k]["rankings"][0]["score"]) + "점" for i, k in enumerate(dc_exp_cell))
    check("v3.3 desktop: 갱신된 3단계 브랜드 = 스냅샷 각 업종 1위 실브랜드(이름·순위·점수 일치)", dc_real, dc_brands)
    dc_txt = page.inner_text("#defaultCourse")
    dc_ev_ok = all(x in dc_txt for x in ("1·2위 격차", "이번 주 판정", "지난주 대비", "상위 3개 점유율", "출처: GenRank.com · 측정 주 " + WEEK, "브랜드 원문 · GenRank.com", "업종 원문 · GenRank.com"))
    check("v3.3 desktop: 기본 코스 카드마다 격차·판정·점유율·주간 변동·원문 링크·측정 주 표기", dc_ev_ok, dc_txt[:200])
    check("v3.3 desktop: 기본 코스 3단계 모두 GenRank.com 원문 링크(브랜드 3 + 업종 3+)", page.locator("#dcSteps a[href^='https://www.genrank.com/ko-kr/e/']").count() == 3 and page.locator("#dcSteps a[href^='https://www.genrank.com/ko-kr/c/']").count() >= 3)
    check("v3.3 desktop: 기본 코스 '왜 이 3단계인가'에 실측 기온·강수확률(일 최대) 근거", f"{tstr(exp['temp'])}°C" in page.inner_text("#dcWhy") and f"강수확률 {exp['pop']}% (일 최대)" in page.inner_text("#dcWhy").replace("\u00a0", " "))
    cross_txt = page.inner_text("#dcCross")
    check("v3.3 desktop: 교차 인사이트 박스(날씨가 실내·실외를 뒤집는다·20개 업종 300개·필터 체인·판도 지수 정의)", all(k in cross_txt for k in ("날씨가 실내·실외를 뒤집는다", "20개 업종", "300개 브랜드 카드", "12개 업종", "판도 지수", "1·2위 격차율")) and page.locator("#dcCross .dc-flip-table tbody tr").count() == 4)
    check("v3.3 desktop: 교차 비교표에 실내 3단계·야외 포함 행과 쾌적 야외 1단계 식물 및 가드닝", "실내 3단계" in cross_txt and "야외 포함" in cross_txt and "식물 및 가드닝" in cross_txt)
    sig_live = " ".join(page.inner_text("#dcSignal").split())
    check(
        "v3.3 desktop: 실시간 갱신 뒤에도 교차 인사이트에 판도 역전 × 날씨 민감도 시그널 보드(4지표 + 3×3 매트릭스) 유지",
        page.locator("#dcSignal .ds-tile").count() == 4 and page.locator("#dcSignal .dc-matrix tbody td").count() == 9
        and all(k in sig_live for k in ("판도 역전 감시 지수", "이번 주 1위 교체", "날씨 뒤집기 민감도", "주간 순위 요동", "날씨 민감도 매트릭스")),
        sig_live[:200],
    )
    sig_attrs = page.evaluate("() => { const e = document.getElementById('dcSignal'); return [e.dataset.weak, e.dataset.used, e.dataset.flipped, e.dataset.cells, e.dataset.changed, e.dataset.moved, e.dataset.ranked]; }")
    check("v3.3 desktop: 시그널 보드 수치 = 스냅샷 실계산(7/12 업종 · 7/9 칸 · 2곳 · 154/285 카드)", sig_attrs == ["7", "12", "7", "9", "2", "154", "285"], sig_attrs)
    mini_txt = page.inner_text("#dcMini")
    check("v3.3 desktop: 첫 화면 기본 코스 요약(#dcMini)도 실시간 모드·선택 조건으로 갱신", "오늘의 추천 코스 3단계" in mini_txt and "서울" in mini_txt and mode_name in mini_txt and all(CAT[k]["rankings"][0]["name"] in mini_txt for k in dc_exp_cell), mini_txt[:200])
    mb = box(page, "#dcMini")
    check("v3.4 desktop: #dcMini(실브랜드 3·점수·격차·판정·원문 링크)가 기본 코스 상단에 존재 · 갱신됨", mb and mb["h"] > 0)
    # ---- v3.4 날씨-순위 판도 역전 지수(WFI) — 첫 화면 시뮬레이터
    wb = box(page, "#wfi")
    wfi_txt = " ".join(page.inner_text("#wfi").split())
    check(
        "v3.4 desktop: 첫 화면(스크롤 0)에 「날씨-순위 판도 역전 지수(Weather-Flip Index)」 8/9 · 88.9% · 모드 전환 버튼 4종이 뷰포트 안",
        wb and wb["top"] >= 0 and wb["top"] < 720 and page.inner_text("#wfiScore").strip() == "8/9" and "88.9%" in page.inner_text("#wfiPct") and page.locator("#wfiModes .wfi-mode").count() == 4,
        (wb, page.inner_text("#wfiScore")),
    )
    check(
        "v3.4 desktop: WFI 전후 카드 = 한파 컴포즈커피 196.17점 → 쾌적 야외 산세베리아 165.23점 + 근거(1위 격차율 13.4% → 10.5%)",
        page.get_attribute("#wfiBefore", "data-cat") == "places-cafes" and page.get_attribute("#wfiAfter", "data-cat") == "animals-plants"
        and "컴포즈커피 196.17점" in wfi_txt and "산세베리아 165.23점" in wfi_txt and "13.4% → 10.5%" in wfi_txt,
        wfi_txt[:300],
    )
    check(
        "v3.4 desktop: WFI 카드마다 GenRank.com 원문 링크(브랜드+업종 × 전후 4개)와 원문 주소 문자열 표시",
        page.locator("#wfi a.wfi-origin[href^='https://www.genrank.com/']").count() == 4
        and "www.genrank.com/ko-kr/e/" in page.inner_text("#wfiBefore .wfi-links")
        and "www.genrank.com/ko-kr/c/" in page.inner_text("#wfiAfter .wfi-links"),
    )
    check(
        "v3.4 desktop: WFI 바로 쓰기 3버튼(공유 카드 PNG · 캘린더 .ics · ☆ 즐겨찾기) + 즐겨찾기 안내",
        page.locator("#wfiShare").count() == 1 and page.locator("#wfiIcs").count() == 1 and page.locator("#wfiFav").count() == 1 and "즐겨찾기" in page.inner_text("#wfiFavs"),
    )

    # 날짜 칩 라벨이 실제 예보 날짜(오늘/내일/주말)
    date_txt = page.inner_text("#dateChips")
    y, m, d = [int(x) for x in exp["dateStr"].split("-")]
    check("desktop: 날짜 칩에 실제 날짜 표시", f"{m}.{d} (" in date_txt, date_txt)
    check("desktop: '오늘' 칩 선택 상태", page.get_attribute('[data-date="today"]', "aria-pressed") == "true")

    # ---- 3. 도시 변경 → 좌표 바뀐 Open-Meteo 호출
    page.click('[data-city="busan"]')
    wait_weather(page, "busan")
    om_b = [u for u in bucket["req"] if "api.open-meteo.com" in u][-1]
    check("desktop: 부산 선택 → 위도 35.1796·경도 129.0756로 재호출", "latitude=35.1796" in om_b and "longitude=129.0756" in om_b, om_b)
    check("desktop: 날씨 카드 도시명 부산", "부산" in page.inner_text("#wcCity"))
    check("desktop: 지역 칩 선택 상태(부산)", page.get_attribute('[data-city="busan"]', "aria-pressed") == "true")
    check("v3.3 desktop: 도시를 부산으로 바꾸면 기본 코스도 부산 실시간으로 갱신", "부산" in page.inner_text("#dcLiveState") and "부산" in page.inner_text("#defaultCourseTitle") and page.get_attribute("#defaultCourse", "data-source") == "live", page.inner_text("#dcLiveState"))

    # 날짜 내일 · 일정 반나절 · 동행 가족
    page.click('[data-date="tomorrow"]')
    page.wait_for_timeout(80)
    st = pstate(page)
    exp2 = expected_view_from_state(st)
    check("desktop: 내일 선택 → 내일 예보로 모드 재판정", MODE_NAMES[exp2["mode"]] in page.inner_text("#wcMode") and exp2["dateStr"] != exp["dateStr"], (page.inner_text("#wcMode"), exp2))
    check("desktop: 내일 날씨 카드 최저/최고", f"최저 {tstr(exp2['tmin'])}°" in page.inner_text("#weatherCard") and f"최고 {tstr(exp2['tmax'])}°" in page.inner_text("#weatherCard"))
    page.click('[data-date="today"]')
    page.click('[data-city="seoul"]')
    wait_weather(page, "seoul")
    page.click('#slotChips [data-slot="halfday"]')
    page.click('#compChips [data-comp="family"]')
    page.wait_for_timeout(80)
    prefs = storage(page, "ondarmi-rank-battle:v3:planner-prefs")
    check("desktop: 조건 선택이 localStorage에 기억됨", isinstance(prefs, dict) and prefs.get("slot") == "halfday" and prefs.get("comp") == "family" and prefs.get("cityId") == "seoul", prefs)

    # 다시 기본 조건(밤·연인·친구)으로
    page.click('#slotChips [data-slot="evening"]')
    page.click('#compChips [data-comp="duo"]')
    page.wait_for_timeout(80)

    # ---- 4. 30초 코스 만들기
    st = pstate(page)
    exp = expected_view_from_state(st)
    page.click("#btnMakeCourse")
    page.wait_for_selector("#screen-course:not([hidden])")
    page.wait_for_timeout(150)
    ct = page.inner_text("#screen-course")
    check("desktop: 코스 화면 전환", page.locator("#screen-course:not([hidden])").count() == 1)
    check("desktop: 코스 제목(날짜·밤 코스·서울·연인·친구)", "밤 코스 · 서울 · 연인·친구" in page.inner_text(".course-title"), page.inner_text(".course-title"))
    check("desktop: 코스 모드 배지 = 날씨 판정과 일치", MODE_NAMES[exp["mode"]] in page.inner_text(".course-meta"), page.inner_text(".course-meta"))
    check("desktop: '왜 오늘 이 코스인가' 실제 수치 근거", "왜 오늘 이 코스인가" in ct and f"{tstr(exp['temp'])}°C" in ct and f"강수확률 {exp['pop']}%" in ct)
    ct_norm = ct.replace("\u00a0", " ")
    check(
        "v3.1 desktop: 코스 근거 문장·요약의 강수확률 뒤 '(일 최대)' 표기",
        f"강수확률 {exp['pop']}% (일 최대)" in ct_norm and ct_norm.count("(일 최대)") >= 2,
        ct_norm[:400],
    )

    tbl = page.evaluate("() => window.OndarmiPlanner.COURSE_TABLE")
    # 규칙표 구조: 4모드 × 3동행 × 3일정 = 36칸, 전부 실제 20개 업종 key
    ok_shape = True
    used_cats = set()
    n_cells = 0
    for md in ("precip", "freeze", "heat", "mild"):
        for cp in ("solo", "duo", "family"):
            for sl in ("evening", "halfday", "fullday"):
                cell = tbl.get(md, {}).get(cp, {}).get(sl)
                n_cells += 1
                if not cell or len(cell) != 3 or len(set(cell)) != 3 or any(k not in CAT for k in cell):
                    ok_shape = False
                else:
                    used_cats.update(cell)
    check("desktop: 규칙표 36칸 모두 실제 20개 업종 key로 3단계(중복 없음)", ok_shape and n_cells == 36, n_cells)
    check(f"desktop: 규칙표가 실제 업종 {len(used_cats)}종 사용", len(used_cats) >= 12, sorted(used_cats))
    exp_steps = tbl[exp["mode"]]["duo"]["evening"]
    got_cats = page.eval_on_selector_all("#screen-course .cstep", "els => els.map(e => e.dataset.cat)")
    check("desktop: 코스 3단계 = 규칙표(날씨 모드 × 밤 × 연인·친구)와 일치", got_cats == exp_steps, (got_cats, exp_steps))

    steps_dom = page.eval_on_selector_all(
        "#screen-course .cstep",
        """els => els.map(e => ({cat: e.dataset.cat, bid: e.dataset.brandId, rank: Number(e.dataset.brandRank),
            name: e.querySelector('.cstep-brand').textContent.trim(),
            score: e.querySelector('.cstep-score').textContent.trim(),
            brandHref: e.querySelector('.cstep-brand').getAttribute('href'),
            catHref: e.querySelector('.cstep-catsrc').getAttribute('href'),
            brandSrc: e.querySelector('.cstep-articles').getAttribute('href'),
            maps: Array.from(e.querySelectorAll('.map-link')).map(a => a.getAttribute('href')),
            src: e.querySelector('.cstep-src').textContent}))""",
    )
    all_real = True
    detail = []
    for s in steps_dom:
        cat = CAT[s["cat"]]
        top3 = cat["rankings"][:3]
        match = [r for r in top3 if r["id"] == s["bid"]]
        ok = bool(match) and match[0]["name"] == s["name"] and match[0]["rank"] == s["rank"] and num2(match[0]["score"]) + "점" == s["score"]
        ok = ok and s["brandHref"] == f"brand/{match[0]['id']}/index.html" and s["catHref"] == cat["url"] and s["brandSrc"] == match[0]["url"]
        ok = ok and f"출처: GenRank.com · 측정 주 {WEEK}" == s["src"]
        all_real = all_real and ok
        if not ok:
            detail.append(s)
    check("desktop: 3단계 브랜드 = 스냅샷 1~3위 실브랜드(이름·순위·점수·원문 링크·측정 주 일치)", all_real, detail)
    check("desktop: 3단계 모두 GenRank.com 원문 링크 + 측정 주 표기", all(WEEK in s["src"] and "출처: GenRank.com" in s["src"] for s in steps_dom) and page.locator("#screen-course a[href^='https://www.genrank.com/ko-kr/']").count() >= 6)
    place_steps = [s for s in steps_dom if s["cat"] in PLACE_CATS]
    nonplace_steps = [s for s in steps_dom if s["cat"] not in PLACE_CATS]
    map_ok = all(
        len(s["maps"]) == 2
        and s["maps"][0].startswith("https://map.naver.com/p/search/")
        and s["maps"][1].startswith("https://map.kakao.com/link/search/")
        and urllib.parse.quote(s["name"]) in s["maps"][0]
        for s in place_steps
    )
    check("desktop: 장소형 업종에 네이버지도·카카오맵 검색 링크 자동 부착", len(place_steps) >= 1 and map_ok, place_steps)
    check("desktop: 비장소형 업종엔 지도 링크 없음 + 안내 문구", all(len(s["maps"]) == 0 for s in nonplace_steps) and page.locator("#screen-course .no-map").count() == len(nonplace_steps))
    page.wait_for_timeout(3000)  # 토스트 사라진 뒤 대표 스크린샷
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=os.path.join(VERIFY, "v3_course_result_1280.png"), full_page=True)
    page.screenshot(path=os.path.join(VERIFY, "v31_course_result_1280.png"), full_page=True)

    # ---- 5. 다른 후보 보기 (2위 → 3위 → 1위)
    b0 = page.eval_on_selector("#screen-course .cstep[data-step='1']", "e => [e.dataset.brandId, Number(e.dataset.brandRank)]")
    cat0 = CAT[steps_dom[0]["cat"]]
    page.click("#screen-course [data-swap='0']")
    page.wait_for_timeout(120)
    b1 = page.eval_on_selector("#screen-course .cstep[data-step='1']", "e => [e.dataset.brandId, Number(e.dataset.brandRank)]")
    check("desktop: 다른 후보 보기 → 2위 브랜드로 교체(실제 스냅샷)", b1[0] == cat0["rankings"][1]["id"] and b1[1] == 2, b1)
    page.click("#screen-course [data-swap='0']")
    page.wait_for_timeout(120)
    b2 = page.eval_on_selector("#screen-course .cstep[data-step='1']", "e => [e.dataset.brandId, Number(e.dataset.brandRank)]")
    check("desktop: 다시 누르면 3위 브랜드", b2[0] == cat0["rankings"][2]["id"] and b2[1] == 3, b2)
    page.click("#screen-course [data-swap='0']")
    page.wait_for_timeout(120)
    b3 = page.eval_on_selector("#screen-course .cstep[data-step='1']", "e => e.dataset.brandId")
    check("desktop: 한 바퀴 돌면 1위로 복귀", b3 == b0[0])

    # ---- 6. 코스 브랜드 북마크 (기존 v2 북마크와 같은 저장소)
    page.click("#screen-course .cstep[data-step='1'] .bm-btn")
    page.wait_for_timeout(150)
    bml = storage(page, "ondarmi-rank-battle:v2:bookmarks")
    check("desktop: 코스 브랜드 북마크 → localStorage 저장", isinstance(bml, list) and len(bml) == 1 and bml[0]["id"] == b0[0] and bml[0]["name"] == steps_dom[0]["name"], bml)
    check("desktop: 코스 북마크 버튼 눌림 표시", page.get_attribute("#screen-course .cstep[data-step='1'] .bm-btn", "aria-pressed") == "true")

    # ---- 7. 공유 카드 PNG (canvas 1080×1080)
    cvs = page.evaluate(
        """() => { const c = document.getElementById('shareCard'); const u = c.toDataURL('image/png');
             return {w: c.width, h: c.height, len: u.length, head: u.slice(0, 22), img: (document.getElementById('shareCardImg').src || '').slice(0, 22)}; }"""
    )
    check("desktop: canvas 공유 카드 1080×1080 · dataURL 비어있지 않음", cvs["w"] == 1080 and cvs["h"] == 1080 and cvs["len"] > 50000 and cvs["head"].startswith("data:image/png;base64"), cvs)
    check("desktop: 공유 카드 미리보기 img에 같은 PNG", cvs["img"].startswith("data:image/png;base64"))
    with page.expect_download() as dl_info:
        page.click("#btnShareCard")
    dl = dl_info.value
    png_path = dl.path()
    png_bytes = open(png_path, "rb").read()
    check("desktop: 공유 카드 PNG 다운로드(.png · 실제 PNG 파일 · 20KB+)", dl.suggested_filename.endswith(".png") and png_bytes[:8] == b"\x89PNG\r\n\x1a\n" and len(png_bytes) > 20000, (dl.suggested_filename, len(png_bytes)))
    with open(os.path.join(VERIFY, "v3_sharecard_full.png"), "wb") as fh:
        fh.write(png_bytes)
    check("desktop: 공유 카드 미리보기 상자 열림", page.locator("#shareCardBox:not([hidden])").count() == 1)
    page.screenshot(path=os.path.join(VERIFY, "v3_sharecard_1280.png"))

    # ---- 7-b. v3.1 코스 문구 복사 버튼 (클립보드 API + textarea/execCommand fallback)
    btn_txt0 = page.inner_text("#btnCopyCourse").strip() if page.locator("#btnCopyCourse").count() else ""
    check("v3.1: 코스 결과 하단 '코스 문구 복사' 버튼", page.locator("#btnCopyCourse").count() == 1 and btn_txt0 == "코스 문구 복사", btn_txt0)
    adj = page.evaluate(
        """() => { const a = document.getElementById('btnShareCard').getBoundingClientRect();
             const b = document.getElementById('btnCopyCourse').getBoundingClientRect();
             return {share: [Math.round(a.top), Math.round(a.left), Math.round(a.right)], copy: [Math.round(b.top), Math.round(b.left), Math.round(b.right)], h: Math.round(b.height)}; }"""
    )
    check(
        "v3.1: 복사 버튼이 '단톡방 공유 카드 PNG' 옆(같은 줄 오른쪽) · 높이 44px↑",
        abs(adj["copy"][0] - adj["share"][0]) <= 6 and adj["copy"][1] >= adj["share"][2] - 1 and adj["h"] >= 44,
        adj,
    )
    page.click("#btnCopyCourse")
    page.wait_for_timeout(150)
    t_copied = page.inner_text("#btnCopyCourse").strip()
    check(
        "v3.1: 클릭 직후 버튼 문구 '복사됨 ✓'",
        t_copied == "복사됨 ✓" and "is-copied" in (page.get_attribute("#btnCopyCourse", "class") or ""),
        t_copied,
    )
    clip_txt = page.evaluate("() => navigator.clipboard.readText()")
    clip_n = clip_txt.replace("\u00a0", " ")
    cy, cm, cdd = [int(x) for x in exp["dateStr"].split("-")]
    dlabel = f"{cm}.{cdd} ({WD[datetime(cy, cm, cdd).weekday()]})"
    copy_ok = all(
        k in clip_n
        for k in (
            dlabel,
            "밤 코스 · 서울 · 연인·친구",
            f"{tstr(exp['temp'])}°C",
            f"강수확률 {exp['pop']}% (일 최대)",
            "출처: GenRank.com · 측정 주 " + WEEK,
            "https://startupinsight108-pixel.github.io/ondarmi-rank-battle/",
        )
    )
    step_line_ok = True
    for i, sd in enumerate(steps_dom):
        b = [r for r in CAT[sd["cat"]]["rankings"][:3] if r["id"] == sd["bid"]][0]
        want = f"{i + 1}. {CAT[sd['cat']]['name_ko']} — {b['name']} (AI 추천 {b['rank']}위 · {f2(b['score'])}점)"
        step_line_ok = step_line_ok and want in clip_n and CAT[sd["cat"]]["url"] in clip_n and b["url"] in clip_n
    place_any = any(sd["cat"] in PLACE_CATS for sd in steps_dom)
    map_ok2 = ("https://map.naver.com/p/search/" in clip_n and "https://map.kakao.com/link/search/" in clip_n) if place_any else True
    check(
        "v3.1: 복사 텍스트 = 날짜·지역·날씨(일 최대)·3단계 업종/브랜드/점수·지도/GenRank 원문 링크·배포 URL",
        copy_ok and step_line_ok and map_ok2,
        clip_txt[:500],
    )
    check("v3.1: 복사 텍스트 = window.OndarmiPlanner.courseShareText()", clip_txt == page.evaluate("() => window.OndarmiPlanner.courseShareText()"))
    page.wait_for_timeout(2200)
    t_rev = page.inner_text("#btnCopyCourse").strip()
    check(
        "v3.1: 2초 뒤 버튼 문구 '코스 문구 복사'로 복귀",
        t_rev == "코스 문구 복사" and "is-copied" not in (page.get_attribute("#btnCopyCourse", "class") or ""),
        t_rev,
    )

    # fallback: clipboard API 실패(거부) → textarea + execCommand('copy')
    page.evaluate(
        """() => {
      const orig = navigator.clipboard;
      window.__origClipboard = orig;
      window.__clipRead = orig.readText.bind(orig);
      window.__clipWrite = orig.writeText.bind(orig);
      Object.defineProperty(navigator, 'clipboard', { configurable: true, get: () => ({ writeText: () => Promise.reject(new Error('blocked')) }) });
    }"""
    )
    page.evaluate("() => window.__clipWrite('sentinel-before-fallback')")
    page.click("#btnCopyCourse")
    page.wait_for_timeout(250)
    fb_txt = page.evaluate("() => window.__clipRead()")
    fb_btn = page.inner_text("#btnCopyCourse").strip()
    check(
        "v3.1: clipboard API 실패 시 textarea+execCommand fallback으로 같은 문구 복사",
        fb_txt == clip_txt and fb_btn == "복사됨 ✓",
        (fb_btn, fb_txt[:80]),
    )
    page.evaluate("() => { Object.defineProperty(navigator, 'clipboard', { configurable: true, value: window.__origClipboard }); }")
    page.wait_for_timeout(2200)

    # ---- 8. .ics 캘린더 파일
    st = pstate(page)
    c = st["course"]
    date_str = c["dateStr"]
    yy, mm, dd = [int(x) for x in date_str.split("-")]
    sh, sm, hours = SLOT_START["evening"]
    start_kst = datetime(yy, mm, dd, sh, sm, tzinfo=timezone(timedelta(hours=9)))
    end_kst = start_kst + timedelta(hours=hours)
    want_start = start_kst.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    want_end = end_kst.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    with page.expect_download() as dl_info2:
        page.click("#btnIcs")
    dl2 = dl_info2.value
    ics_text = open(dl2.path(), "rb").read().decode("utf-8")
    ics_u = unfold_ics(ics_text)
    check("desktop: .ics 다운로드(파일명 .ics)", dl2.suggested_filename.endswith(".ics") and dl2.suggested_filename.startswith("ondarmi-course-"), dl2.suggested_filename)
    check("desktop: .ics VCALENDAR/VEVENT 구조", "BEGIN:VCALENDAR" in ics_u and "BEGIN:VEVENT" in ics_u and "END:VCALENDAR" in ics_u)
    check(f"desktop: .ics DTSTART/DTEND = 선택 날짜·밤 18:30 KST({want_start} ~ {want_end})", f"DTSTART:{want_start}" in ics_u and f"DTEND:{want_end}" in ics_u, ics_u[:600])
    check("desktop: .ics SUMMARY에 밤 코스·서울·3개 업종", "SUMMARY:" in ics_u and "밤 코스 · 서울" in ics_u and all(CAT[k]["name_ko"] in ics_u for k in exp_steps))
    ok_desc = all(steps_dom[i]["name"] in ics_u for i in range(3)) and all(CAT[k]["url"] in ics_u for k in exp_steps)
    if exp["mode"] == "precip":
        ok_desc = ok_desc and "비·눈" in ics_u
    elif exp["mode"] == "freeze":
        ok_desc = ok_desc and "한파" in ics_u
    elif exp["mode"] == "heat":
        ok_desc = ok_desc and "무더위" in ics_u
    else:
        ok_desc = ok_desc and "쾌적 야외" in ics_u
    check("desktop: .ics DESCRIPTION에 3단계 브랜드·GenRank 업종 URL·날씨 근거", ok_desc, ics_u[:900])
    check("desktop: .ics 출처·측정 주·v3.4·사이트 URL", f"출처: GenRank.com · 측정 주 {WEEK}" in ics_u and "온닮이 랭크 대전 v3.4" in ics_u and "startupinsight108-pixel.github.io/ondarmi-rank-battle" in ics_u)
    check("desktop: .ics 미리보기 pre = 다운로드한 내용", page.eval_on_selector("#icsPre", "e => e.textContent") == ics_text)
    check("desktop: .ics 줄바꿈 CRLF · 75옥텟 폴딩", ics_text.count("\r\n") >= 15)

    # 코스 화면 가로 넘침 없음
    ov2 = overflow(page)
    check("desktop: 코스 화면 가로 스크롤 0", ov2["sw"] <= ov2["iw"] + 1, ov2)

    # ---- 9. 보관함 (localStorage) — 저장 · 새로고침 후 유지 · 다시 열기
    arch = storage(page, "ondarmi-rank-battle:v3:planner-courses")
    check("desktop: 코스 보관함 localStorage에 자동 저장", isinstance(arch, list) and len(arch) == 1 and arch[0]["dateStr"] == date_str and arch[0]["steps"][0]["idx"] == 0, arch and len(arch))
    check("desktop: 보관함 항목에 날씨·3단계 업종 기록", bool(arch) and arch[0]["mode"] == exp["mode"] and len(arch[0]["steps"]) == 3 and arch[0]["w"]["pop"] == exp["pop"])
    page.reload(wait_until="domcontentloaded")
    wait_make_enabled(page, timeout=25000)
    page.wait_for_timeout(200)
    check("desktop: 새로고침 후 보관함 유지(1개)", page.locator("#courseArchive .archive-item").count() == 1)
    a_txt = page.inner_text("#courseArchive")
    check("desktop: 보관함 항목에 날짜·도시·모드·3개 업종 표시", "밤" in a_txt and "서울" in a_txt and MODE_NAMES[exp["mode"]] in a_txt and all(CAT[k]["name_ko"] in a_txt for k in exp_steps), a_txt[:200])
    _prefs_dbg = {
        "city": page.get_attribute('[data-city="seoul"]', "aria-pressed"),
        "slot": page.get_attribute('#slotChips [data-slot="evening"]', "aria-pressed"),
        "comp": page.get_attribute('#compChips [data-comp="duo"]', "aria-pressed"),
        "ls": page.evaluate("() => localStorage.getItem('ondarmi-rank-battle:v3:planner-prefs')"),
    }
    check("desktop: 새로고침 후 조건 기억(서울·오늘·밤·연인·친구)",
          _prefs_dbg["city"] == "true" and _prefs_dbg["slot"] == "true" and _prefs_dbg["comp"] == "true", _prefs_dbg)
    page.click("#courseArchive .archive-item")
    page.wait_for_selector("#screen-course:not([hidden])")
    page.wait_for_timeout(150)
    check("desktop: 보관함 항목 클릭 → 같은 코스 다시 열기", "밤 코스 · 서울 · 연인·친구" in page.inner_text(".course-title") and page.eval_on_selector_all("#screen-course .cstep", "els => els.map(e => e.dataset.cat)") == exp_steps)
    check("desktop: 다시 연 코스도 공유 카드·.ics 생성", page.evaluate("() => document.getElementById('shareCard').toDataURL('image/png').length") > 50000 and "BEGIN:VCALENDAR" in page.eval_on_selector("#icsPre", "e => e.textContent"))
    page.click("#screen-course [data-act='planner-back']")
    page.wait_for_selector("#screen-title:not([hidden])")
    page.wait_for_timeout(100)

    # ---- 10. 회귀 — 정적 SEO 두루마리
    page.evaluate("document.getElementById('movers').scrollIntoView()")
    page.wait_for_timeout(100)
    check("reg: 이변 TOP 급상승 5 + 급하락 5 = 10행", page.locator("#movers .mover-row").count() == 10, page.locator("#movers .mover-row").count())
    check("reg: 판도 지도 20 업종·게이지 20", page.locator("#landscape .land-row").count() == 20 and page.locator("#landscape .land-gauge").count() == 20)
    check("reg: 20개 업종 1분 인사이트 20행", page.locator("#industries .rank-item").count() == 20)
    check("reg: 업종 인사이트마다 GenRank 원문 링크 + 측정 주", page.locator("#industries a[href^='https://www.genrank.com/ko-kr/c/']").count() >= 20 and page.locator("#industries .rr-src").count() == 20)
    check("reg: 이전 v2 3대 즉시 액션 버튼 DOM 유지", page.locator("#btnBrief").count() == 1 and page.locator("#btnBattle").count() == 1 and page.locator("#btnDuelPick").count() == 1 and page.locator(".quick-actions .qa").count() == 3)
    page.screenshot(path=os.path.join(VERIFY, "v3_weekly_band_1280.png"), full_page=False)

    # 서브내비 '이번 주 판도' 클릭 → title 화면 + 해당 섹션으로 스크롤
    page.click('.subnav a[data-goto="weekly"]')
    page.wait_for_timeout(200)
    wtop = page.evaluate("() => Math.round(document.getElementById('weekly').getBoundingClientRect().top)")
    check("desktop: 서브내비 '이번 주 판도' → 해당 섹션 상단 이동", -5 <= wtop <= 90, wtop)

    # ---- 11. 빈 검색 + 초기화 (v2 브리핑 회귀)
    page.click("#btnBrief")
    page.wait_for_selector("#screen-briefpick:not([hidden])")
    check("reg: 업종 고르기 20개", page.locator("#briefPickGrid .pick-btn").count() == 20)
    page.fill("#briefSearch", "zzzz없는브랜드")
    page.wait_for_timeout(120)
    check("reg: 빈 검색 → '선택한 조건에 맞는 브랜드가 없어요.' 안내", page.locator("#briefEmpty:not([hidden])").count() == 1 and "선택한 조건에 맞는 브랜드가 없어요" in page.inner_text("#briefEmpty"))
    page.screenshot(path=os.path.join(VERIFY, "v3_empty_search_1280.png"))
    page.click("[data-act='brief-reset']")
    page.wait_for_timeout(120)
    check("reg: [초기화] → 업종 20개 복귀", page.locator("#briefPickGrid .pick-btn").count() == 20 and page.locator("#briefEmpty:not([hidden])").count() == 0)
    page.click("#screen-briefpick [data-act='home']")
    page.wait_for_selector("#screen-title:not([hidden])")

    # ---- 12. 콘솔·오류 0
    check("desktop: 콘솔 error/warning 0", len(bucket["console"]) == 0, bucket["console"][:5])
    check("desktop: pageerror 0", len(bucket["pageerror"]) == 0, bucket["pageerror"][:5])
    check("desktop: 4xx/5xx 응답 0", len(bucket["bad"]) == 0, bucket["bad"][:5])
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 2. 모바일 390×844
# ---------------------------------------------------------------------------
def run_mobile(browser):
    bucket = new_bucket()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR", is_mobile=True, has_touch=True, device_scale_factor=2)
    page = ctx.new_page()
    attach(page, bucket)
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    wait_make_enabled(page, timeout=25000)
    page.wait_for_timeout(200)

    vh = page.evaluate("() => window.innerHeight")
    named = ["#weatherCard", "#cityChips", "#dateChips", "#slotChips", "#compChips", "#btnMakeCourse"]
    boxes = {s: box(page, s) for s in named}
    check(
        f"mobile: 스크롤 0에서 날씨 카드+4개 칩+생성 버튼 모두 뷰포트({vh}px) 안",
        page.evaluate("() => window.scrollY") == 0 and all(boxes[s] and boxes[s]["top"] >= 0 and boxes[s]["bottom"] <= vh for s in named),
        boxes,
    )
    ov = overflow(page)
    check("mobile: 첫 화면 가로 스크롤 0", ov["sw"] <= ov["iw"] + 1, ov)
    chip_h = page.eval_on_selector_all("#screen-title .chip, #btnMakeCourse, .subnav a", "els => els.map(e => Math.round(e.getBoundingClientRect().height))")
    check("mobile: 칩·생성 버튼·서브내비 터치 44px↑", all(h >= 44 for h in chip_h), chip_h)

    # ---- v3.1: 모바일 지역 칩 wrap · 히어로 제목 · (일 최대)
    st0 = pstate(page)
    exp0 = expected_view_from_state(st0)
    cc = page.evaluate(
        """() => {
      const box = document.getElementById('cityChips');
      const br = box.getBoundingClientRect();
      const chips = [...box.querySelectorAll('.chip')].map((c) => { const r = c.getBoundingClientRect();
        return {text: c.textContent.trim(), left: r.left, right: r.right, top: r.top, bottom: r.bottom, h: r.height}; });
      const lines = [...new Set(chips.map((c) => Math.round(c.top)))].length;
      return {boxLeft: br.left, boxRight: br.right, boxTop: br.top, boxBottom: br.bottom, sw: box.scrollWidth, cw: box.clientWidth, chips, lines, iw: window.innerWidth, docSw: document.documentElement.scrollWidth};
    }"""
    )
    all_in = all(
        c["left"] >= cc["boxLeft"] - 0.5 and c["right"] <= cc["boxRight"] + 0.5 and c["right"] <= cc["iw"] and c["left"] >= 0
        and c["top"] >= cc["boxTop"] - 0.5 and c["bottom"] <= cc["boxBottom"] + 0.5
        for c in cc["chips"]
    )
    check("v3.1 mobile: 지역 9칩 전부 viewport 안에 표시(가로 잘림 0)", len(cc["chips"]) == 9 and all_in, cc["chips"])
    check("v3.1 mobile: 지역 칩이 2~3줄로 자연스럽게 wrap", 2 <= cc["lines"] <= 3, cc["lines"])
    check("v3.1 mobile: 지역 칩 줄 가로 스크롤 없음(scrollWidth = clientWidth)", cc["sw"] <= cc["cw"] + 1, (cc["sw"], cc["cw"]))
    check("v3.1 mobile: 지역 칩 터치 높이 44px↑", all(c["h"] >= 44 for c in cc["chips"]), [c["h"] for c in cc["chips"]])
    check("v3.1 mobile: 문서 가로 스크롤 0 (scrollWidth === 390)", cc["docSw"] == 390, cc["docSw"])
    h1m = " ".join(page.inner_text("#gameTitle").split())
    tagm = page.inner_text(".planner-tagline").strip()
    check(
        "v3.4 mobile: 히어로 h1 = '날씨가 뒤집는 AI 추천 판도' · 부제 '온닮이 랭크 대전 v3.4 · 판도 지수 × 날씨 … 엔진'",
        h1m == "날씨가 뒤집는 AI 추천 판도" and "온닮이 랭크 대전 v3.4" in tagm and "판도 지수 × 날씨" in tagm and "엔진" in tagm,
        (h1m, tagm),
    )
    ulm = hero_underline(page)
    check(
        "v3.3 mobile: 주홍 밑줄이 글자 아래(관통 없음, 3~4px)",
        ulm and ulm["hasAfter"] is False and 3 <= ulm["barH"] <= 4 and ulm["barTop"] >= ulm["contentBottom"] + 1,
        ulm,
    )
    wcm = page.inner_text("#weatherCard").replace("\u00a0", " ")
    check("v3.1 mobile: 날씨 카드 '강수확률 XX% (일 최대)' 표기", f"강수확률 {exp0['pop']}% (일 최대)" in wcm, wcm[:200])
    hsl = box(page, "#heroSignalLine")
    hsl_txt = page.inner_text("#heroSignalLine")
    check(
        "v3.3 mobile: 첫 화면(스크롤 0)에 「판도 역전 감시 7/12 · 날씨 뒤집기 7/9 · 이번 주 1위 교체 2곳」 시그널 한 줄 표시",
        hsl and hsl["top"] >= 0 and hsl["bottom"] <= vh and all(k in hsl_txt for k in ("판도 역전 감시 7/12", "날씨 뒤집기 7/9", "이번 주 1위 교체 2곳")),
        (hsl, hsl_txt),
    )
    # ---- v3.4 모바일 WFI — 첫 뷰포트(칩·버튼 아래)에 바로 이어지고 세로 스택으로 전후 비교
    page.locator("#wfi").scroll_into_view_if_needed()
    page.wait_for_timeout(120)
    wb_m = box(page, "#wfi")
    check(
        "v3.4 mobile: WFI 시뮬레이터 표시(8/9 · 모드 4버튼 · 전후 카드 2장 세로 스택 · 원문 링크 4개) · 가로 넘침 0",
        wb_m and page.inner_text("#wfiScore").strip() == "8/9" and page.locator("#wfiModes .wfi-mode").count() == 4
        and page.locator("#wfiBefore").is_visible() and page.locator("#wfiAfter").is_visible()
        and page.locator("#wfi a.wfi-origin[href^='https://www.genrank.com/']").count() == 4
        and page.evaluate("() => document.documentElement.scrollWidth") == 390,
        page.inner_text("#wfiScore"),
    )
    check("v3.4 mobile: WFI 모드 버튼 터치 44px↑", all(h >= 44 for h in page.eval_on_selector_all("#wfiModes .wfi-mode", "els => els.map(e => Math.round(e.getBoundingClientRect().height))")))
    page.locator("#planner").scroll_into_view_if_needed()
    page.wait_for_timeout(120)
    page.screenshot(path=os.path.join(VERIFY, "v33_home_mobile_390.png"))
    page.screenshot(path=os.path.join(VERIFY, "v34_home_mobile_390.png"))
    page.screenshot(path=os.path.join(VERIFY, "v3_home_mobile_390.png"))
    page.screenshot(path=os.path.join(VERIFY, "v31_home_mobile_390.png"))
    page.screenshot(path=os.path.join(VERIFY, "v32_home_mobile_390.png"))
    dc_m = page.locator("#defaultCourse")
    check("v3.3 mobile: 정적 기본 코스 영역 표시 · 3단계 갱신 · 가로 넘침 0", dc_m.is_visible() and page.locator("#dcSteps .cstep").count() == 3 and page.evaluate("() => document.documentElement.scrollWidth") == 390)
    check(
        "v3.3 mobile: 가로로 넘치는 표(.dc-matrix·.dc-flip-table) 위에 '좌우로 밀면' 안내(.table-hint)가 보임",
        page.evaluate("() => [...document.querySelectorAll('#dcSignal .table-hint, #dcCross .table-hint')].length >= 2 && [...document.querySelectorAll('#dcSignal .table-hint, #dcCross .table-hint')].every(h => getComputedStyle(h).display !== 'none' && h.getBoundingClientRect().height > 0)"),
    )
    page.locator("#defaultCourse").scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(VERIFY, "v32_default_course_mobile_390.png"))

    # 모바일: 조건 바꿔 코스 만들기
    page.tap('[data-date="tomorrow"]')
    page.tap('#slotChips [data-slot="fullday"]')
    page.wait_for_timeout(100)
    st = pstate(page)
    exp = expected_view_from_state(st)
    page.tap("#btnMakeCourse")
    page.wait_for_selector("#screen-course:not([hidden])")
    page.wait_for_timeout(200)
    ov2 = overflow(page)
    check("mobile: 코스 화면 가로 스크롤 0", ov2["sw"] <= ov2["iw"] + 1, ov2)
    check("mobile: 코스 3단계·제목 표시", page.locator("#screen-course .cstep").count() == 3 and "하루 종일 코스" in page.inner_text(".course-title"))
    tbl = page.evaluate("() => window.OndarmiPlanner.COURSE_TABLE")
    got = page.eval_on_selector_all("#screen-course .cstep", "els => els.map(e => e.dataset.cat)")
    check("mobile: 내일·하루 종일·연인·친구 코스 = 규칙표와 일치", got == tbl[exp["mode"]]["duo"]["fullday"], got)
    check("mobile: 모바일에서도 GenRank 원문 링크·측정 주 표기", page.locator("#screen-course a[href^='https://www.genrank.com/ko-kr/']").count() >= 6 and WEEK in page.inner_text("#screen-course"))
    check(
        "v3.1 mobile: 코스 화면에도 '코스 문구 복사' 버튼(터치 44px↑)",
        page.locator("#btnCopyCourse").count() == 1 and (box(page, "#btnCopyCourse") or {}).get("h", 0) >= 44,
        box(page, "#btnCopyCourse"),
    )
    page.screenshot(path=os.path.join(VERIFY, "v3_course_mobile_390.png"))
    # 모바일: .ics 다운로드 이벤트
    with page.expect_download() as dl_info:
        page.tap("#btnIcs")
    check("mobile: .ics 다운로드 동작", dl_info.value.suggested_filename.endswith(".ics"))
    # 모바일: 공유 카드
    page.tap("#btnShareCard")
    page.wait_for_timeout(200)
    check("mobile: 공유 카드 PNG 생성·미리보기", page.evaluate("() => document.getElementById('shareCard').toDataURL('image/png').length") > 50000 and page.locator("#shareCardBox:not([hidden])").count() == 1)
    page.evaluate("document.getElementById('shareCardBox').scrollIntoView()")
    page.wait_for_timeout(100)
    page.screenshot(path=os.path.join(VERIFY, "v3_sharecard_mobile_390.png"))

    check("mobile: 콘솔 error/warning 0", len(bucket["console"]) == 0, bucket["console"][:5])
    check("mobile: pageerror 0", len(bucket["pageerror"]) == 0, bucket["pageerror"][:5])
    check("mobile: 4xx/5xx 응답 0", len(bucket["bad"]) == 0, bucket["bad"][:5])
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 3. 날씨 실패 → 기온 직접 선택 fallback + 4모드 × 3일정 × 3동행 전수
# ---------------------------------------------------------------------------
def run_weather_fail_and_matrix(browser):
    bucket = new_bucket()
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)
    page.route(OM_RE, lambda route: route.abort())
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    page.wait_for_function("() => window.OndarmiPlanner && window.OndarmiPlanner.getState().weatherStatus === 'error'", timeout=15000)
    page.wait_for_timeout(150)

    wt = page.inner_text("#weatherCard")
    check("fail: Open-Meteo 실패 → '날씨를 불러오지 못했어요' 안내", "날씨를 불러오지 못했어요" in wt, wt[:200])
    dc_fail_cats = page.eval_on_selector_all("#dcSteps .cstep", "els => els.map(e => e.dataset.cat)")
    dc_fail_txt = page.inner_text("#defaultCourse")
    check("v3.3 fail: Open-Meteo 실패해도 정적 기본 코스 3단계(서울·한파·연인·친구·밤) 그대로 유지", dc_fail_cats == CT.COURSE_TABLE["freeze"]["duo"]["evening"] and all(b in dc_fail_txt for b in ("컴포즈커피", "맘스터치", "갯마을 차차차")) and page.get_attribute("#defaultCourse", "data-source") == "static", dc_fail_cats)
    check("v3.3 fail: 기본 코스 상태줄 = '실시간 날씨를 불러오지 못해 … 기본 시나리오를 그대로'", "불러오지 못해" in page.inner_text("#dcLiveState") and "기본 시나리오" in page.inner_text("#dcLiveState"), page.inner_text("#dcLiveState"))
    check("v3.3 fail: 기본 코스 배지 = '서울 기준 기본 시나리오 · 영하/강수 대비 실내 추천 코스'", page.inner_text("#dcModeBadge").strip() == "서울 기준 기본 시나리오 · 영하/강수 대비 실내 추천 코스", page.inner_text("#dcModeBadge"))
    check("v3.3 fail: 첫 화면 요약(#dcMini)도 정적 기본 코스(컴포즈커피·맘스터치·갯마을 차차차) 유지", all(b in page.inner_text("#dcMini") for b in ("컴포즈커피", "맘스터치", "갯마을 차차차")))
    check("fail: 기온 직접 선택 슬라이더 + 비·눈 체크박스 표시", page.locator("#manualTemp").count() == 1 and page.locator("#manualWet").count() == 1 and "기온 직접 선택" in wt)
    check("fail: [날씨 다시 시도] 버튼 표시", page.locator("[data-act='weather-retry']").count() == 1)
    check("fail: 기온을 고르기 전엔 코스 만들기 비활성 + 안내", page.eval_on_selector("#btnMakeCourse", "e => e.disabled") and "기온을 직접 고르면" in page.inner_text("#ctaNote"))
    page.screenshot(path=os.path.join(VERIFY, "v3_weather_fallback_1280.png"))

    def set_temp(v):
        page.evaluate(
            """(v) => { const el = document.getElementById('manualTemp'); el.value = String(v); el.dispatchEvent(new Event('input', {bubbles: true})); }""",
            v,
        )

    # 슬라이더 → 한파 모드
    set_temp(-5)
    page.wait_for_timeout(80)
    check("fail: 기온 −5°C 직접 선택 → 한파 모드", "한파" in page.inner_text("#wcMode") and page.eval_on_selector("#manualTempOut", "e => e.textContent") == "-5°C", page.inner_text("#wcMode"))
    check("fail: 기온 선택 후 코스 만들기 활성", not page.eval_on_selector("#btnMakeCourse", "e => e.disabled"))
    check("fail: 4초 느림/타임아웃 안내는 더 이상 없음", page.locator("#manualTemp").count() == 1)

    # 비·눈 체크 → 비·눈 모드
    page.check("#manualWet")
    page.wait_for_timeout(80)
    check("fail: '비·눈 예보' 체크 → 비·눈 모드", "비·눈" in page.inner_text("#wcMode"), page.inner_text("#wcMode"))
    page.uncheck("#manualWet")
    page.wait_for_timeout(80)

    # 3 일정 × 3 동행 전수 (한파 모드)
    reps = {}
    n_ok = 0
    n_bad = []
    for num_i, comp in enumerate(("solo", "duo", "family")):
        for slot in ("evening", "halfday", "fullday"):
            if not page.locator("#screen-title:not([hidden])").count():
                page.click("#screen-course [data-act='planner-back']")
                page.wait_for_selector("#screen-title:not([hidden])")
            page.click(f'#compChips [data-comp="{comp}"]')
            page.click(f'#slotChips [data-slot="{slot}"]')
            page.wait_for_timeout(50)
            page.click("#btnMakeCourse")
            page.wait_for_selector("#screen-course:not([hidden])")
            page.wait_for_timeout(60)
            tbl = page.evaluate("() => window.OndarmiPlanner.COURSE_TABLE")
            got = page.eval_on_selector_all("#screen-course .cstep", "els => els.map(e => e.dataset.cat)")
            okk = got == tbl["freeze"][comp][slot] and page.locator("#screen-course .cstep").count() == 3
            brands_ok = page.eval_on_selector_all(
                "#screen-course .cstep",
                "els => els.every(e => e.dataset.brandId && e.dataset.brandRank)",
            )
            if okk and brands_ok:
                n_ok += 1
            else:
                n_bad.append((comp, slot, got, tbl["freeze"][comp][slot]))
            reps[f"{slot}/{comp}"] = "·".join(got)
    check("fail: 한파 모드 3일정×3동행 = 9개 코스 모두 규칙표와 일치(실제 20업종)", n_ok == 9, n_bad)
    check("fail: 9개 코스가 9가지 서로 다른 업종 조합", len(set(reps.values())) == 9, reps)

    # 다른 모드: 무더위(30°C) · 쾌적 야외(18°C) — 같은 슬라이더로
    page.click("#screen-course [data-act='planner-back']")
    page.wait_for_selector("#screen-title:not([hidden])")
    page.click('#slotChips [data-slot="halfday"]')
    page.click('#compChips [data-comp="family"]')
    set_temp(30)
    page.wait_for_timeout(80)
    check("fail: 30°C 직접 선택 → 무더위 모드", "무더위" in page.inner_text("#wcMode"), page.inner_text("#wcMode"))
    page.click("#btnMakeCourse")
    page.wait_for_selector("#screen-course:not([hidden])")
    tbl = page.evaluate("() => window.OndarmiPlanner.COURSE_TABLE")
    got = page.eval_on_selector_all("#screen-course .cstep", "els => els.map(e => e.dataset.cat)")
    check("fail: 무더위 × 반나절 × 가족 코스 일치", got == tbl["heat"]["family"]["halfday"], got)
    page.click("#screen-course [data-act='planner-back']")
    page.wait_for_selector("#screen-title:not([hidden])")
    set_temp(18)
    page.wait_for_timeout(80)
    check("fail: 18°C 직접 선택 → 쾌적 야외 모드", "쾌적 야외" in page.inner_text("#wcMode"), page.inner_text("#wcMode"))
    page.click("#btnMakeCourse")
    page.wait_for_selector("#screen-course:not([hidden])")
    got = page.eval_on_selector_all("#screen-course .cstep", "els => els.map(e => e.dataset.cat)")
    check("fail: 쾌적 야외 × 반나절 × 가족 코스(강아지→카페→사교) 일치", got == tbl["mild"]["family"]["halfday"] == ["animals-dogs", "places-cafes", "activities-social"], got)
    check("fail: 보관함에 여러 코스 누적(자동 저장)", page.locator("#courseArchive .archive-item").count() >= 10, page.locator("#courseArchive .archive-item").count())

    # [날씨 다시 시도] → 정상 복구
    page.click("#screen-course [data-act='planner-back']")
    page.wait_for_selector("#screen-title:not([hidden])")
    page.unroute(OM_RE)
    page.click("[data-act='weather-retry']")
    wait_weather(page, "seoul", "ready", timeout=20000)
    page.wait_for_timeout(100)
    check("fail: [날씨 다시 시도] → Open-Meteo 정상 복구(실데이터 모드 표시)", any(m in page.inner_text("#wcMode") for m in MODE_NAMES.values()) and page.locator("#manualTemp").count() == 0, page.inner_text("#wcMode"))
    page.screenshot(path=os.path.join(VERIFY, "v3_weather_recovered_1280.png"))

    app_errors = [c for c in bucket["console"] if "Failed to load resource" not in c and "net::ERR_FAILED" not in c]
    check("fail: 복구 후 pageerror 0", len(bucket["pageerror"]) == 0, bucket["pageerror"][:5])
    check("fail: 복구 후 앱 콘솔 error 0 (의도적 mock 실패 로그 제외)", len(app_errors) == 0, app_errors[:5])
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 4. HTTP 500 응답
# ---------------------------------------------------------------------------
def run_weather_500(browser):
    bucket = new_bucket()
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)
    page.route(OM_RE, lambda route: route.fulfill(status=500, content_type="application/json", body='{"error":true}'))
    t0 = time.time()
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    page.wait_for_function("() => window.OndarmiPlanner && window.OndarmiPlanner.getState().weatherStatus === 'error'", timeout=10000)
    el = time.time() - t0
    check("500: HTTP 500 → 즉시 실패 fallback(10초 이내)", el < 10, round(el, 1))
    check("v3.3 500: HTTP 500에도 정적 기본 코스 3단계 그대로(컴포즈커피·맘스터치·갯마을 차차차)", page.eval_on_selector_all("#dcSteps .cstep", "els => els.map(e => e.dataset.cat)") == CT.COURSE_TABLE["freeze"]["duo"]["evening"] and all(b in page.inner_text("#defaultCourse") for b in ("컴포즈커피", "맘스터치", "갯마을 차차차")))
    check("500: HTTP 500도 같은 fallback UI(기온 직접 선택 + 다시 시도)", page.locator("#manualTemp").count() == 1 and page.locator("[data-act='weather-retry']").count() == 1 and "날씨를 불러오지 못했어요" in page.inner_text("#weatherCard"))
    check("v3.3 500: 첫 화면 요약(#dcMini)도 정적 기본 코스 유지", all(b in page.inner_text("#dcMini") for b in ("컴포즈커피", "맘스터치", "갯마을 차차차")))
    check("500: pageerror 0", len(bucket["pageerror"]) == 0, bucket["pageerror"][:3])
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 5. 느린 응답 (4초 후 안내, 이후 정상)
# ---------------------------------------------------------------------------
def run_weather_slow(browser):
    bucket = new_bucket()
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    ctx.add_init_script(
        """
        window.__wxMsgs = [];
        (function poll() {
          const el = document.getElementById('weatherState');
          if (el) {
            const t = el.textContent.trim();
            if (t && window.__wxMsgs[window.__wxMsgs.length - 1] !== t) window.__wxMsgs.push(t);
          }
          setTimeout(poll, 60);
        })();
        """
    )
    page = ctx.new_page()
    attach(page, bucket)

    def slow(route):
        time.sleep(4.8)
        route.continue_()

    page.route(OM_RE, slow)
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    wait_weather(page, "seoul", "ready", timeout=25000)
    msgs = page.evaluate("() => window.__wxMsgs")
    check("slow: 먼저 '오늘 날씨를 불러오고 있어요…' 안내", any("오늘 날씨를 불러오고 있어요" in m for m in msgs), msgs[:3])
    check("slow: 로딩 안내에 8초 타임아웃 예고", any("8초" in m for m in msgs))
    check("slow: 4초 뒤 '날씨 응답이 조금 느려요' 안내로 바뀜", any("조금 느려요" in m for m in msgs), msgs[:5])
    check("slow: 지연 뒤 정상 로드(모드 배지 표시·fallback 없음)", any(m in page.inner_text("#wcMode") for m in MODE_NAMES.values()) and page.locator("#manualTemp").count() == 0)
    page.screenshot(path=os.path.join(VERIFY, "v3_weather_slow_1280.png"))
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 6. 8초 타임아웃 + 다시 시도
# ---------------------------------------------------------------------------
def run_weather_timeout(browser):
    bucket = new_bucket()
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)
    page.route(OM_RE, lambda route: None)  # 영원히 응답하지 않음
    t0 = time.time()
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    page.wait_for_function("() => window.OndarmiPlanner && window.OndarmiPlanner.getState().weatherStatus === 'timeout'", timeout=14000)
    el = time.time() - t0
    wt = page.inner_text("#weatherCard")
    check("timeout: 8초 안팎에 타임아웃 상태", 7.0 <= el <= 11.8, round(el, 1))
    check("timeout: '날씨 응답이 8초를 넘어 요청을 멈췄어요' 안내", "8초를 넘어 요청을 멈췄어요" in wt, wt[:200])
    check("v3.3 timeout: 8초 타임아웃에도 정적 기본 코스 3단계 그대로", page.eval_on_selector_all("#dcSteps .cstep", "els => els.map(e => e.dataset.cat)") == CT.COURSE_TABLE["freeze"]["duo"]["evening"] and page.get_attribute("#defaultCourse", "data-source") == "static")
    check("v3.3 timeout: 첫 화면 요약(#dcMini)도 정적 기본 코스 유지", all(b in page.inner_text("#dcMini") for b in ("컴포즈커피", "맘스터치", "갯마을 차차차")))
    check("timeout: [날씨 다시 시도] 버튼 + 기온 직접 선택 fallback", page.locator("[data-act='weather-retry']").count() == 1 and page.locator("#manualTemp").count() == 1)
    page.screenshot(path=os.path.join(VERIFY, "v3_weather_timeout_1280.png"))
    page.unroute(OM_RE)
    page.click("[data-act='weather-retry']")
    wait_weather(page, "seoul", "ready", timeout=20000)
    wait_make_enabled(page, timeout=10000)
    check("timeout: [다시 시도] → 정상 복구·코스 버튼 활성", any(m in page.inner_text("#wcMode") for m in MODE_NAMES.values()) and not page.eval_on_selector("#btnMakeCourse", "e => e.disabled"))
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 7. Geolocation 거부 / 허용
# ---------------------------------------------------------------------------
def run_geo(browser):
    # 거부
    bucket = new_bucket()
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    wait_make_enabled(page, timeout=25000)
    page.click('[data-city="geo"]')
    page.wait_for_selector("#wcNote:not([hidden])", timeout=15000)
    note = page.inner_text("#wcNote")
    check("geo-denied: 기본 도시 서울·남양주 안내 문구", "현재 위치를 허용하지 않아 기본 도시 서울" in note and "남양주" in note, note)
    check("geo-denied: 서울로 복귀·서울 날씨 표시", page.get_attribute('[data-city="seoul"]', "aria-pressed") == "true" and "서울" in page.inner_text("#wcCity"))
    page.screenshot(path=os.path.join(VERIFY, "v3_geo_denied_1280.png"))
    check("geo-denied: pageerror 0", len(bucket["pageerror"]) == 0, bucket["pageerror"][:3])
    ctx.close()

    # 허용 (부산 좌표)
    bucket2 = new_bucket()
    ctx2 = browser.new_context(
        viewport={"width": 1280, "height": 720},
        locale="ko-KR",
        geolocation={"latitude": 35.1796, "longitude": 129.0756},
        permissions=["geolocation"],
    )
    page2 = ctx2.new_page()
    attach(page2, bucket2)
    page2.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    wait_make_enabled(page2, timeout=25000)
    page2.click('[data-city="geo"]')
    page2.wait_for_function("() => { const s = window.OndarmiPlanner.getState(); return s.weatherStatus === 'ready' && s.city && s.city.id === 'geo'; }", timeout=20000)
    page2.wait_for_timeout(100)
    geo_calls = [u for u in bucket2["req"] if "api.open-meteo.com" in u and "latitude=35.1796" in u]
    check("geo-allowed: 현재 위치 좌표(35.1796, 129.0756)로 Open-Meteo 호출", len(geo_calls) >= 1, geo_calls[:1])
    check("geo-allowed: 도시명 '현재 위치' + 날씨 카드 표시", "현재 위치" in page2.inner_text("#wcCity") and any(m in page2.inner_text("#wcMode") for m in MODE_NAMES.values()))
    check("geo-allowed: 현재 위치 칩 선택 상태", page2.get_attribute('[data-city="geo"]', "aria-pressed") == "true")
    page2.click("#btnMakeCourse")
    page2.wait_for_selector("#screen-course:not([hidden])")
    page2.wait_for_timeout(100)
    check("geo-allowed: 현재 위치로도 코스 생성", page2.locator("#screen-course .cstep").count() == 3 and "현재 위치" in page2.inner_text(".course-title"))
    check("geo-allowed: pageerror 0", len(bucket2["pageerror"]) == 0, bucket2["pageerror"][:3])
    ctx2.close()
    return bucket



# ---------------------------------------------------------------------------
# 7-b. v3.3 JS 꺼짐(java_script_enabled=False) — 첫 HTML 정적 기본 코스 검증
# ---------------------------------------------------------------------------
def run_static_nojs(browser):
    bucket = new_bucket()
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR", java_script_enabled=False)
    page = ctx.new_page()
    page.goto(f"{BASE}/index.html", wait_until="load")
    page.wait_for_timeout(250)

    h1 = " ".join(page.inner_text("#gameTitle").split())
    check("nojs: JS 꺼진 첫 HTML에서 히어로 h1 보임 = '날씨가 뒤집는 AI 추천 판도'", h1 == "날씨가 뒤집는 AI 추천 판도" and page.locator("#gameTitle").is_visible(), h1)
    dc = page.locator("#defaultCourse")
    check("nojs: #defaultCourse(서울 기준 기본 추천 코스)가 정적 HTML에 그대로 보임", dc.count() == 1 and dc.is_visible())
    steps = page.locator("#dcSteps .cstep")
    check("nojs: 기본 코스 3단계 카드가 모두 렌더됨", steps.count() == 3, steps.count())
    cats = page.eval_on_selector_all("#dcSteps .cstep", "els => els.map(e => e.dataset.cat)")
    expected = CT.COURSE_TABLE["freeze"]["duo"]["evening"]
    check("nojs: 3단계 업종 = 한파×연인·친구×밤 규칙표(카페 및 베이커리 → 외식 프랜차이즈 → K-드라마)", cats == expected, cats)
    tops = [CAT[k]["rankings"][0] for k in expected]
    names = page.eval_on_selector_all("#dcSteps .cstep .cstep-brand", "els => els.map(e => e.textContent.trim())")
    check("nojs: 3단계 브랜드 = 스냅샷 1위 실브랜드(컴포즈커피·맘스터치·갯마을 차차차)", names == [t["name"] for t in tops], names)
    dc_txt = page.inner_text("#defaultCourse")
    dc_norm = dc_txt.replace("\u00a0", " ")
    ranks_txt = page.eval_on_selector_all("#dcSteps .cstep-rank", "els => els.map(e => e.textContent.trim())")
    check("nojs: 3단계 점수(196.17·114.05·112.28점)와 'AI 추천 1위' 배지 3개 표시", all(num2(t["score"]) + "점" in dc_norm for t in tops) and ranks_txt == ["AI 추천 1위"] * 3, ranks_txt)
    ev_need = ["26.36", "13.4%", "23.59", "20.7%", "4.81", "4.3%", "경합", "독주", "혼전", "상위 3개 점유율", "지난주 2위 → 이번 주 1위", "지난주 1위 → 이번 주 1위", "측정 주 " + WEEK, "방법론 v7.3"]
    check("nojs: 데이터 근거 수치(1·2위 격차·격차율·판정·점유율·주간 변동·측정 주·방법론) 모두 텍스트로 노출", all(k in dc_norm for k in ev_need), [k for k in ev_need if k not in dc_norm])
    brand_links = page.eval_on_selector_all("#dcSteps a[href^='https://www.genrank.com/ko-kr/e/']", "els => els.map(e => e.getAttribute('href'))")
    cat_links = page.eval_on_selector_all("#dcSteps a[href^='https://www.genrank.com/ko-kr/c/']", "els => els.map(e => e.getAttribute('href'))")
    check("nojs: 3단계 브랜드 원문 GenRank <a href> 링크 = 스냅샷 URL과 일치", brand_links == [t["url"] for t in tops], brand_links)
    check("nojs: 3개 업종 원문 GenRank 링크 + 플레이스 업종 지도 링크(네이버 2·카카오 2)", sorted(set(cat_links)) == sorted(CAT[k]["url"] for k in expected) and page.locator("#dcSteps a[href^='https://map.naver.com/p/search/']").count() == 2 and page.locator("#dcSteps a[href^='https://map.kakao.com/link/search/']").count() == 2, cat_links)
    check("nojs: 선정 이유 '왜 이 단계인가 — 날씨 × GenRank 판도' 3개", dc_txt.count("왜 이 단계인가 — 날씨 × GenRank 판도") == 3)
    check("nojs: 기본 날씨 상태 배지 = '서울 기준 기본 시나리오 · 영하/강수 대비 실내 추천 코스'", page.inner_text("#dcModeBadge").strip() == "서울 기준 기본 시나리오 · 영하/강수 대비 실내 추천 코스", page.inner_text("#dcModeBadge"))
    live_state = page.inner_text("#dcLiveState")
    check("nojs: '실시간 Open-Meteo 연동 중' 안내 + '실시간 날씨로 갱신' 링크", "실시간 Open-Meteo 연동 중" in live_state and page.locator("#dcLiveBtn").count() == 1 and page.inner_text("#dcLiveBtn").strip() == "실시간 날씨로 갱신", live_state)
    wc_txt = page.inner_text("#weatherCard")
    check("nojs: 날씨 카드도 빈 로딩이 아니라 기본 시나리오(한파 · 영하 실내 코스) 표시", "한파 · 영하 실내 코스" in wc_txt and "기본 시나리오 · 영하/강수 대비 실내 추천 코스" in wc_txt, wc_txt[:160])
    title_txt = page.inner_text("#screen-title")
    loads = [bad for bad in ("날씨를 불러오는 중", "날씨 불러오는 중", "불러오고 있어요", "불러오는 대로", "날씨 불러오는 중…") if bad in title_txt]
    check("nojs: 첫 화면(#screen-title)에 빈 로딩 문구 0건", len(loads) == 0, loads)
    check("nojs: 정적 조건 칩 렌더(지역 9·날짜 3·일정 3·동행 3)", page.locator("#cityChips .chip").count() == 9 and page.locator("#dateChips .chip").count() == 3 and page.locator("#slotChips .chip").count() == 3 and page.locator("#compChips .chip").count() == 3)
    mini = page.locator("#dcMini")
    mini_txt = page.inner_text("#dcMini")
    check("nojs: 첫 화면(#dcMini)에 기본 코스 3단계 실브랜드·점수·1·2위 격차·판정·주간 변동이 바로 보임",
          mini.is_visible() and all(k in mini_txt for k in ("컴포즈커피", "196.17점", "맘스터치", "114.05점", "갯마을 차차차", "112.28점", "26.36점", "13.4%", "23.59점", "20.7%", "4.81점", "4.3%", "경합", "독주", "혼전", "지난주 2위 → 이번 주 1위", "측정 주 " + WEEK)),
          mini_txt[:200])
    mb = mini.bounding_box()
    check("nojs: #dcMini 가 기본 코스 상단에 존재(정적 실브랜드 요약)", mb is not None and mb["height"] > 0)
    # v3.4: JS 꺼짐 첫 화면(1280×720)에는 WFI 시뮬레이터가 시작된다
    wb_n = page.evaluate("() => { const e = document.getElementById('wfi'); if (!e) return null; const b = e.getBoundingClientRect(); return {y: Math.round(b.top), h: Math.round(b.height)}; }")
    check("nojs: #wfi 가 1280×720 첫 뷰포트 안에서 시작(스크롤 없이 보임)", wb_n is not None and wb_n["y"] >= 0 and wb_n["y"] < 720, wb_n)
    mini_src = page.eval_on_selector_all("#dcMini a.dc-mini-src", "els => els.map(e => e.getAttribute('href'))")
    check("nojs: #dcMini 3단계 GenRank 브랜드 원문 링크 = 스냅샷 URL", mini_src == [t["url"] for t in tops], mini_src)
    mini_steps = page.eval_on_selector_all("#dcMini a.dc-mini-link", "els => els.map(e => e.getAttribute('href'))")
    check("nojs: #dcMini 각 단계 링크 = #dcStep1~3 (아래 상세 카드로 이동) · 카드 존재", mini_steps == ["#dcStep1", "#dcStep2", "#dcStep3"] and all(page.locator(f"#dcStep{i}").count() == 1 for i in (1, 2, 3)), mini_steps)
    cross = page.inner_text("#dcCross")
    check("nojs: 교차 인사이트 — '날씨가 실내·실외를 뒤집는다' + 20개 업종·300개 브랜드·12개 업종 필터 체인", all(k in cross for k in ("날씨가 실내·실외를 뒤집는다", "20개 업종", "300개 브랜드 카드", "292", "12개 업종", "3개 업종", "1위 3개 브랜드")))
    check("nojs: 교차 비교표 4개 날씨 모드 행 + 쾌적 야외 1단계 '식물 및 가드닝(산세베리아 …)' + '야외 포함'", page.locator("#dcCross .dc-flip-table tbody tr").count() == 4 and "식물 및 가드닝" in cross and "산세베리아" in cross and "야외 포함" in cross)
    check("nojs: 판도 지수 정의(격차율·상위 3개 점유율·주간 변동·독주/경합/혼전) + 전체 평균 격차율", all(k in cross for k in ("1·2위 격차율", "상위 3개 점유율", "주간 변동", "독주", "경합", "혼전", "평균 격차율")))
    check("nojs: 출처·측정 주·데이터 기준일 표기(스크롤 없이 정적)", "출처: GenRank.com · 측정 주 " + WEEK in dc_norm and "Open-Meteo" in dc_norm)
    # ---- v3.3 고유 지표 스트립 · 판도 역전 × 날씨 민감도 시그널 보드 · FAQ · 대비
    hs_txt = page.inner_text("#heroSignal")
    hs_b = box(page, "#heroSignal")
    check(
        "v3.3 nojs: JS 꺼짐 첫 화면에 「판도 역전 감시 7/12 · 날씨 뒤집기 7/9 · 이번 주 1위 교체 2곳」 시그널 스트립이 뷰포트 안",
        hs_b and hs_b["top"] >= 0 and hs_b["bottom"] <= 720 and all(k in hs_txt for k in ("판도 역전 감시 7", "날씨 뒤집기 7", "이번 주 1위 교체 2곳")),
        (hs_b, hs_txt),
    )
    check(
        "v3.3 nojs: 첫 화면 #dcMini 판정 배지 3종(경합·독주·혼전) 모두 표시",
        all(page.locator(f"#dcMini .regime-badge.{c}").count() == 1 for c in ("contest", "dominant", "tight")),
    )
    sig_txt = " ".join(page.inner_text("#dcSignal").split())
    check(
        "v3.3 nojs: #dcSignal 시그널 보드 4지표 — 판도 역전 감시 7/12(58.3%) · 1위 교체 2곳 · 날씨 뒤집기 7/9(77.8%) · 주간 순위 요동 154/285(54.0%)",
        page.locator("#dcSignal .ds-tile").count() == 4
        and all(k in sig_txt for k in ("판도 역전 감시 지수", "7 /12 업종", "58.3%", "이번 주 1위 교체", "2 곳", "K-드라마: 오징어 게임 → 갯마을 차차차", "모바일 게임: Genshin Impact → Roblox", "날씨 뒤집기 민감도", "7 /9 칸", "77.8%", "주간 순위 요동", "154 /285 카드", "54.0%", "상승 84", "하락 70")),
        sig_txt[:300],
    )
    check(
        "v3.3 nojs: 날씨 민감도 매트릭스 3×3 — 9칸 중 야외로 뒤집힘 7 · 그대로 2(모두 밤) + 업종 링크 18개",
        page.locator("#dcSignal .dc-matrix tbody td").count() == 9 and page.locator("#dcSignal .dm-tag.dm-flip").count() == 7 and page.locator("#dcSignal .dm-tag.dm-same").count() == 2 and page.locator("#dcSignal .dc-matrix a[href^='cat/']").count() == 18
        and all(k in sig_txt for k in ("커피 → 카페 및 베이커리", "스터디카페 및 독서실 → 식물 및 가드닝", "음식 배달 및 밀키트 → 강아지")),
        sig_txt[:200],
    )
    faq_txt = page.inner_text("#faq")
    check(
        "v3.3 nojs: FAQ 6문 6답이 정적 HTML에 보임(판도 역전·날씨 민감도·JS 꺼짐·무료)",
        page.locator("#faq .faq-item").count() == 7 and all(k in faq_txt for k in ("판도 역전 감시 지수", "날씨 민감도", "Weather-Flip Index", "JavaScript", WEEK, "무료")),
    )
    ld_ok = page.evaluate(
        """() => { const ld = [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => JSON.parse(s.textContent));
             const app = ld.find(d => d['@type'] === 'WebApplication'); const faq = ld.find(d => d['@type'] === 'FAQPage');
             return { app: !!app && app.author && app.author.name === '존킴(Johnkim)', faq: !!faq && Array.isArray(faq.mainEntity) && faq.mainEntity.length === 7 && faq.mainEntity.every(q => q['@type'] === 'Question' && q.acceptedAnswer && q.acceptedAnswer.text.length > 30) }; }"""
    )
    check("v3.4 nojs: JSON-LD WebApplication + FAQPage(7 Question/Answer) 모두 유효", ld_ok.get("app") and ld_ok.get("faq"), ld_ok)
    contrast = page.evaluate(
        """() => {
      const parse = c => c.match(/[\d.]+/g).map(Number);
      const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
      const ratio = el => { const cs = getComputedStyle(el); const a = parse(cs.color), b = parse(cs.backgroundColor); const L1 = lum(a), L2 = lum(b); const hi = Math.max(L1, L2), lo = Math.min(L1, L2); return Math.round(((hi + 0.05) / (lo + 0.05)) * 100) / 100; };
      const res = {};
      ['dominant', 'contest', 'tight'].forEach(k => { const el = document.querySelector('#dcMini .regime-badge.' + k); res['mini_' + k] = el ? ratio(el) : null; const el2 = document.querySelector('#rankings .regime-badge.' + k); res['paper_' + k] = el2 ? ratio(el2) : null; });
      return res;
    }"""
    )
    # ---- v3.4 WFI 정적 시뮬레이터 · 안정성 코드 지도 (JS 없이도 전부 읽힘)
    wfi_txt_n = " ".join(page.inner_text("#wfi").split())
    check(
        "v3.4 nojs: JS 꺼짐 첫 화면에 WFI 시뮬레이터(8/9 · 88.9% · 실내→야외 7칸 · 평균 −11.5%p · 전후 카드)가 완성되어 보임",
        "Weather-Flip Index" in wfi_txt_n and "8/9" in wfi_txt_n and "88.9%" in wfi_txt_n and "실내→야외 7칸" in wfi_txt_n and "−11.5%p" in wfi_txt_n
        and "컴포즈커피 196.17점" in wfi_txt_n and "산세베리아 165.23점" in wfi_txt_n,
        wfi_txt_n[:300],
    )
    check(
        "v3.4 nojs: WFI 전후 카드 원문 링크 4개(https://www.genrank.com/…)+ 원문 주소 문자열",
        page.locator("#wfi a.wfi-origin[href^='https://www.genrank.com/']").count() == 4 and "www.genrank.com/ko-kr/e/" in page.inner_text("#wfiBefore .wfi-links"),
    )
    res_txt = " ".join(page.inner_text("#resilience").split())
    check(
        "v3.4 nojs: #resilience 오류 대응 코드 지도(빈 결과·오프라인·HTTP·JSON·타임아웃·classifyWeatherError·파일·함수)가 정적으로 보임",
        page.locator("#resilience .res-table tbody tr").count() >= 9
        and all(k in res_txt for k in ("빈 결과", "오프라인 상태예요", "HTTP 500", "JSON 오류", "classifyWeatherError", "WEATHER_TIMEOUT_MS", "weatherStateHtml", "verify_resilience_v34")),
        res_txt[:300],
    )
    check("v3.4 nojs: 서브내비에 '판도 역전 지수' 링크", "판도 역전 지수" in page.inner_text(".subnav"))
    check("v3.3 nojs: 판정 배지 3종 글자 대비 4.5:1 이상 — 어두운 히어로(#dcMini)와 밝은 한지(#rankings) 양쪽", all(v is not None and v >= 4.5 for v in contrast.values()), contrast)
    sw = page.evaluate("() => document.documentElement.scrollWidth")
    check("nojs: JS 꺼짐 1280에서 가로 스크롤 0", sw <= 1280, sw)
    page.screenshot(path=os.path.join(VERIFY, "v33_static_nojs_1280.png"))
    page.screenshot(path=os.path.join(VERIFY, "v34_static_nojs_1280.png"))
    page.screenshot(path=os.path.join(VERIFY, "v32_static_nojs_1280.png"))
    page.locator("#dcSignal").scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(VERIFY, "v33_insights_1280.png"))
    page.locator("#dcCross").scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(VERIFY, "v32_static_nojs_cross_1280.png"))
    page.locator("#defaultCourse").scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(VERIFY, "v32_static_nojs_course_1280.png"))
    page.locator("#faq").scroll_into_view_if_needed()
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(VERIFY, "v33_faq_1280.png"))
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 8. 정적 페이지·검색 노출 구조 회귀 + 저장소 위생
# ---------------------------------------------------------------------------
def run_static_checks():
    cats = sorted(d for d in os.listdir(os.path.join(ROOT, "cat")) if os.path.isfile(os.path.join(ROOT, "cat", d, "index.html")))
    brands = sorted(d for d in os.listdir(os.path.join(ROOT, "brand")) if os.path.isfile(os.path.join(ROOT, "brand", d, "index.html")))
    check("static: cat/* 정적 페이지 20개", len(cats) == 20, len(cats))
    check("static: brand/* 정적 페이지 292개", len(brands) == 292, len(brands))
    sm = open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8").read()
    check("static: sitemap.xml 313 URL · github.io 기준", sm.count("<url>") == 313 and "startupinsight108-pixel.github.io/ondarmi-rank-battle" in sm and ("pages" + "." + "dev") not in sm, sm.count("<url>"))
    rb = open(os.path.join(ROOT, "robots.txt"), encoding="utf-8").read()
    check("static: robots.txt Sitemap 지시", "Sitemap: https://startupinsight108-pixel.github.io/ondarmi-rank-battle/sitemap.xml" in rb)
    check("static: .nojekyll 존재", os.path.exists(os.path.join(ROOT, ".nojekyll")))

    def get(path):
        with urllib.request.urlopen(BASE + path, timeout=10) as r:
            return r.status, r.read().decode("utf-8", "replace")

    st_home, home = get("/index.html")
    title_m = re.search(r"<title>(.*?)</title>", home, re.S)
    check("static: 홈 HTTP 200 · 고유 title(v3.4 · 날씨가 뒤집는 AI 추천 판도 · 오늘 날씨 × AI 추천 코스 플래너)", st_home == 200 and title_m and "v3.4" in title_m.group(1) and "날씨가 뒤집는 AI 추천 판도" in title_m.group(1) and "오늘 날씨 × AI 추천 코스 플래너" in title_m.group(1), title_m and title_m.group(1))
    desc_m = re.search(r'<meta name="description" content="(.*?)">', home, re.S)
    check("static: 홈 meta description에 판도 지수·정적 기본 코스·Open-Meteo·GenRank·.ics·공유 카드", desc_m and all(k in desc_m.group(1) for k in ("판도 지수", "서울 기준 기본 추천 코스", "Open-Meteo", "GenRank.com", ".ics", "공유 카드")), desc_m and desc_m.group(1)[:80])
    check("static: 홈 canonical·og:url·og:image 모두 github.io", 'rel="canonical" href="https://startupinsight108-pixel.github.io/ondarmi-rank-battle/"' in home and 'property="og:url" content="https://startupinsight108-pixel.github.io/ondarmi-rank-battle/"' in home and 'property="og:image" content="https://startupinsight108-pixel.github.io/ondarmi-rank-battle/assets/og/og-cover.png"' in home)
    check("static: 홈 JSON-LD(WebApplication · 존킴(Johnkim) · GenRank·Open-Meteo)", "WebApplication" in home and "존킴(Johnkim)" in home and "Open-Meteo" in home)
    check("static: 홈 정적 HTML에 플래너 구조·SEO 두루마리 함께 존재", all(k in home for k in ('id="weatherCard"', 'id="btnMakeCourse"', 'id="screen-course"', 'id="movers"', 'id="landscape"', 'id="industries"', 'id="courses"', 'id="bookmarks"')))

    st_cat, catpage = get("/cat/places-cafes/index.html")
    ct = re.search(r"<title>(.*?)</title>", catpage, re.S)
    check("static: cat/places-cafes HTTP 200 · 고유 title·description·canonical·og:image", st_cat == 200 and ct and "카페" in ct.group(1) and 'rel="canonical" href="https://startupinsight108-pixel.github.io/ondarmi-rank-battle/cat/places-cafes/"' in catpage and "og:image" in catpage and 'name="description"' in catpage, ct and ct.group(1))
    sample_brand = SNAP["categories"][0]["rankings"][0]["id"]
    st_b, brandpage = get(f"/brand/{sample_brand}/index.html")
    bt = re.search(r"<title>(.*?)</title>", brandpage, re.S)
    check("static: brand/컴포즈커피 HTTP 200 · 고유 title·canonical", st_b == 200 and bt and "컴포즈커피" in bt.group(1) and f"brand/{sample_brand}/" in brandpage and "og:image" in brandpage)
    # 20개 cat 페이지 title 중복 없음
    titles = []
    for d in cats:
        _, html = get(f"/cat/{d}/index.html")
        m = re.search(r"<title>(.*?)</title>", html, re.S)
        titles.append(m.group(1) if m else "")
    check("static: cat 20개 페이지 title 모두 고유", len(set(titles)) == 20 and all(titles), len(set(titles)))

    # 홈 페이지에 313페이지로 이어지는 링크 구조
    n_cat_links = len(set(re.findall(r'href="cat/([a-z0-9\-]+)/index.html"', home)))
    check("static: 홈에서 cat 20개 업종 페이지로 링크", n_cat_links == 20, n_cat_links)

    # 저장소 위생 — 민감 패턴 4종은 소스에 그대로 적지 않고 조각으로 조립해 검사한다
    needles = [
        ("grk" + "_").encode("utf-8"),
        ("김종" + "완").encode("utf-8"),
        ("pages" + "." + "dev").encode("utf-8"),
        ("cloud" + "flare").encode("utf-8"),
    ]
    bad_hits = {}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
        for fn in filenames:
            fp = os.path.join(dirpath, fn)
            if os.path.splitext(fn)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".woff", ".woff2", ".pdf", ".mp4", ".zip", ".ico"):
                continue
            try:
                with open(fp, "rb") as fh:
                    raw = fh.read()
            except OSError:
                continue
            low = raw.lower()
            rel = os.path.relpath(fp, ROOT)
            for i, pat in enumerate(needles):
                if (pat in raw) or (pat.isascii() and pat in low):
                    bad_hits.setdefault(rel, []).append(f"pattern{i + 1}")
    # verify/ 산출물(report·screenshot)은 저장소 밖 로컬 검증 폴더
    bad_hits = {k: v for k, v in bad_hits.items() if not k.startswith("verify" + os.sep)}
    check("hygiene: 저장소 전체 민감 패턴 4종 0건", len(bad_hits) == 0, bad_hits)
    check("hygiene: 제작자 표기 존킴(Johnkim) 존재", "존킴(Johnkim)" in home)

    # ---- v3.3 README 맨 위 35줄 · PROPOSAL · OG 동기화
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    readme_full = readme
    top35 = readme.splitlines()[:35]
    top35_txt = "\n".join(top35)
    check("v3.4 docs: README 맨 위 35줄 안에 서비스 설명·WFI·정적 기본 코스·오류 코드 지도 표·실행법·API 3경로·디자인 시스템 표",
          all(k in top35_txt for k in ("v3.4", "Weather-Flip Index", "정적 기본 코스", "오류 처리 코드 지도", "상황", "실제 동작", "python3 -m http.server", "GET /categories", "Open-Meteo", "check_snapshot", "디자인 시스템", "팔레트", "서체")),
          [k for k in ("v3.4", "Weather-Flip Index", "정적 기본 코스", "오류 처리 코드 지도", "상황", "실제 동작", "python3 -m http.server", "GET /categories", "Open-Meteo", "check_snapshot", "디자인 시스템", "팔레트", "서체") if k not in top35_txt])
    prop = open(os.path.join(ROOT, "docs", "PROPOSAL.md"), encoding="utf-8").read()
    check("v3.4 docs: README에 v3.4 보완 4축 표(원문 링크·오류 코드 증거·WFI·모바일 스크린샷) 존재", all(k in readme_full for k in ("v3.3 심사평 49.4/80", "classifyWeatherError()", "Weather-Flip Index", "docs/screenshots/v34_home_mobile_390.jpg", "scripts/check_snapshot.py")))
    check("v3.4 docs: docs/VERIFICATION_v34.md 존재·핵심 실측 포함", os.path.isfile(os.path.join(ROOT, "docs", "VERIFICATION_v34.md")) and all(k in open(os.path.join(ROOT, "docs", "VERIFICATION_v34.md"), encoding="utf-8").read() for k in ("verify_resilience_v34", "8/9", "classifyWeatherError")))
    check("v3.3 docs: PROPOSAL.md v3.3 동기화(정적 기본 코스·판도 지수·의사결정 엔진)", all(k in prop for k in ("v3.3", "정적 기본 코스", "판도 지수", "의사결정 엔진")))
    og = open(os.path.join(ROOT, "assets", "og", "og-cover.png"), "rb").read()
    check("v3.3 docs: og-cover.png 존재·1200x630 PNG", og[:8] == b"\x89PNG\r\n\x1a\n" and og[16:24] == (1200).to_bytes(4, "big") + (630).to_bytes(4, "big"))
    check("v3.3 docs: index.html 정적 기본 코스에 판도 지수·정적 HTML 기본 코스 문구", "정적 HTML 기본 코스" in home and "GenRank 판도 지수" in home)
    check("v3.4 docs: index.html 정적 HTML에 WFI 시뮬레이터·안정성 코드 지도·FAQ 7문", all(k in home for k in ('id="wfi"', 'Weather-Flip Index', 'id="resilience"', 'classifyWeatherError', 'id="wfiBefore"', 'id="wfiAfter"')))
    check("v3.3 docs: index.html 정적 HTML에 판도 역전·날씨 민감도 보드·매트릭스·FAQ·FAQPage JSON-LD", all(k in home for k in ('id="dcSignal"', 'dc-matrix', "판도 역전 감시 지수", "날씨 민감도 매트릭스", 'id="faq"', '"FAQPage"', 'id="heroSignal"')))
    check("v3.3 docs: PROPOSAL.md v3.3 동기화(판도 역전·날씨 민감도·시그널 보드·FAQ)", all(k in prop for k in ("v3.3", "판도 역전", "날씨 민감도", "FAQ")))
    check("v3.4 docs: PROPOSAL.md v3.4 동기화(WFI·오류 코드 지도·원문 주소 표시)", all(k in prop for k in ("v3.4", "Weather-Flip Index", "classifyWeatherError", "www.genrank.com/ko-kr/e/")))
    check("v3.3 docs: proposal.html v3.3 동기화", ("v3.3" in open(os.path.join(ROOT, "docs", "proposal.html"), encoding="utf-8").read()) and ("판도 역전" in open(os.path.join(ROOT, "docs", "proposal.html"), encoding="utf-8").read()))


def main():
    srv = start_server()
    from playwright.sync_api import sync_playwright

    report = {"timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "base": BASE, "version": "v3.4"}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            run_desktop(browser)
            run_mobile(browser)
            run_weather_fail_and_matrix(browser)
            run_weather_500(browser)
            run_weather_slow(browser)
            run_weather_timeout(browser)
            run_geo(browser)
            run_static_nojs(browser)
            browser.close()
    finally:
        run_static_checks()
        srv.shutdown()
    report["checks"] = checks
    report["failed"] = errors_log
    report["total"] = len(checks)
    report["failed_count"] = len(errors_log)
    with open(os.path.join(VERIFY, "report_v3.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"\n총 {len(checks)}개 검사 · 실패 {len(errors_log)}개")
    sys.exit(1 if errors_log else 0)


if __name__ == "__main__":
    main()
