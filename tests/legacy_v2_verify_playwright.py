#!/usr/bin/env python3
"""온닮이 랭크 대전 v2.0 시절 — Playwright 실제 클릭 검증 (기록용 · v3.0 레이아웃에서는 첫 화면 검사가 맞지 않음)

v3.0 레이아웃에서는 첫 화면 3대 액션이 #weekly 밴드로 내려가 이 스크립트의 첫 화면 검사 몇 개가 맞지 않습니다.
현재 검증 스크립트는 tests/verify_playwright_v3.py (140개 검사)입니다.

실행: python3 tests/verify_playwright.py
결과: verify/report.json · verify/rb_*.png · verify/v2_home_1280.png · verify/v2_insight_result_1280.png · verify/v2_home_mobile_390.png

검증 범위
  - 첫 화면 3대 즉시 액션 · 모든 데이터 옆 GenRank.com 원문 링크 + 측정 주
  - 인사이트 수치(격차·격차율·점유율·판정·추격 난이도·변동)가 실제 스냅샷 응답과 일치
  - localStorage 북마크(브랜드·관심 업종) + 주간 점검 스탬프 유지
  - 5라운드 판도 대결 → 결과 → 바로 이어서 할 일(북마크 · 브리핑 복사 · 상세 비교 · 원문)
  - 빈 검색(empty) · 네트워크 실패(error) · 느린 응답(slow) · 8초 타임아웃(timeout) 상태 UI
"""
import functools
import http.server
import json
import os
import socketserver
import sys
import threading
import time
from decimal import Decimal, ROUND_HALF_UP

os.environ.setdefault(
    "LD_LIBRARY_PATH",
    "/workspace/tmp/syslibs/usr/lib/x86_64-linux-gnu:/workspace/tmp/chrome_libs/usr/lib/x86_64-linux-gnu",
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, "verify")
os.makedirs(VERIFY, exist_ok=True)
PORT = 8793
BASE = f"http://127.0.0.1:{PORT}"

SNAP = json.load(open(os.path.join(ROOT, "data", "genrank_snapshot.json"), encoding="utf-8"))
INS = json.load(open(os.path.join(ROOT, "data", "insights.json"), encoding="utf-8"))
WEEK = SNAP["week_start"]
CAT = {c["key"]: c for c in SNAP["categories"]}
ICAT = {c["key"]: c for c in INS["categories"]}


def f2(x):
    return f"{Decimal(str(float(x))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"


NAME2SCORES = {}
for c in SNAP["categories"]:
    for r in c["rankings"]:
        NAME2SCORES.setdefault(r["name"], set()).add(f2(r["score"]))

CAFE = CAT["places-cafes"]
CAFE_INS = ICAT["places-cafes"]
CAFE_TOP1 = CAFE["rankings"][0]
CAFE_TOP2 = CAFE["rankings"][1]
COFFEE = CAT["products-food-coffee"]
COFFEE_INS = ICAT["products-food-coffee"]

checks = []
errors_log = []


def check(name, cond, detail=""):
    checks.append({"name": name, "ok": bool(cond), "detail": str(detail)[:300]})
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
    page.on(
        "console",
        lambda m: bucket["console"].append(f"[{m.type}] {m.text}") if m.type in ("error", "warning") else None,
    )
    page.on("pageerror", lambda e: bucket["pageerror"].append(str(e)))
    page.on("response", lambda r: bucket["bad"].append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.on("requestfailed", lambda r: bucket["failed"].append(f"{r.url} {r.failure}"))


def overflow(page):
    return page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")


def storage(page, key):
    return page.evaluate("(k) => { try { return JSON.parse(localStorage.getItem(k)); } catch(e) { return null; } }", key)


def visible_in_viewport(page, sel):
    """첫 화면(스크롤 0)에서 요소의 아래 끝이 뷰포트 안에 있는지."""
    return page.evaluate(
        """(sel) => { const out = []; document.querySelectorAll(sel).forEach(el => { const b = el.getBoundingClientRect(); out.push({top: Math.round(b.top), bottom: Math.round(b.bottom), h: Math.round(b.height)}); }); return {out, vh: window.innerHeight, sy: window.scrollY}; }""",
        sel,
    )


# ---------------------------------------------------------------------------
# 5라운드 판도 대결 클릭 완주
# ---------------------------------------------------------------------------
def play_battle(page, mobile=False, shot_prefix="rb"):
    page.wait_for_selector("#screen-battle:not([hidden])")
    page.wait_for_selector("#battleStage .bcard")
    check(f"{shot_prefix}: 카드 3장 배치", page.locator("#battleStage .bcard").count() == 3)
    check(f"{shot_prefix}: 라이벌 카드 비공개", page.locator("#rivalCard.is-back").count() == 1)
    check(f"{shot_prefix}: 전술 버튼 2개", page.locator(".tactic-btn").count() == 2)
    check(f"{shot_prefix}: 화면에 '출처: GenRank.com'", "출처: GenRank.com" in page.inner_text(".topbar"))
    banner = page.inner_text("#battleStage")
    check(f"{shot_prefix}: 업종 배너에 판정 배지·측정 주", ("독주" in banner or "경합" in banner or "혼전" in banner) and WEEK in banner)
    if mobile:
        ov = overflow(page)
        check(f"{shot_prefix}: 모바일 배틀 가로 넘침 없음", ov["sw"] <= ov["iw"] + 1, ov)
        page.screenshot(path=os.path.join(VERIFY, f"{shot_prefix}_battle_390.png"))
    else:
        page.screenshot(path=os.path.join(VERIFY, f"{shot_prefix}_battle_1280.png"))

    rounds = 0
    first_reveal_shot = False
    while rounds < 8:
        rounds += 1
        tactic = "attack" if rounds % 2 == 1 else "defend"
        page.click(f'.tactic-btn[data-tactic="{tactic}"]')
        is_on = page.eval_on_selector(f'.tactic-btn[data-tactic="{tactic}"]', "e => e.classList.contains('is-on')")
        check(f"{shot_prefix}: {rounds}라운드 전술 선택({tactic})", is_on)
        page.click("#battleStage .bcard >> nth=0")
        page.wait_for_selector("#battleReveal:not([hidden])")
        page.wait_for_timeout(820)

        rev = page.inner_text("#battleReveal")
        check(f"{shot_prefix}: {rounds}라운드 결과에 출처 표기", "출처: GenRank.com" in rev)
        check(f"{shot_prefix}: {rounds}라운드 결과에 측정 주", WEEK in rev)
        check(f"{shot_prefix}: {rounds}라운드 결과에 업종 판세 한 줄", "이 업종 판세" in rev)
        links = page.eval_on_selector_all(
            "#battleReveal a[href^='https://www.genrank.com/ko-kr/']",
            "els => els.map(a => ({href: a.href, t: a.target, r: a.rel}))",
        )
        check(f"{shot_prefix}: {rounds}라운드 GenRank 원문 링크 3개+", len(links) >= 3, len(links))
        check(
            f"{shot_prefix}: {rounds}라운드 링크 새 창+noopener",
            all(l["t"] == "_blank" and "noopener" in (l["r"] or "") for l in links),
        )
        cols = page.eval_on_selector_all(
            "#battleReveal .vs-col",
            "els => els.map(c => ({name: c.querySelector('.vs-brand').textContent.trim(), score: c.querySelector('.score-big').textContent.trim()}))",
        )
        real = len(cols) == 2 and all(col["score"] in NAME2SCORES.get(col["name"], set()) for col in cols)
        check(f"{shot_prefix}: {rounds}라운드 점수가 GenRank 스냅샷 실값", real, cols)
        if not first_reveal_shot:
            page.screenshot(path=os.path.join(VERIFY, ("rb_mobile_reveal_390.png" if mobile else "rb_reveal_1280.png")))
            first_reveal_shot = True

        btn = page.locator("#battleReveal [data-act]")
        act = btn.get_attribute("data-act")
        btn.click()
        page.wait_for_timeout(200)
        if act == "battle-finish":
            break
        page.wait_for_selector("#battleStage .bcard")

    page.wait_for_selector("#screen-result:not([hidden])")
    return rounds


# ---------------------------------------------------------------------------
# 데스크톱
# ---------------------------------------------------------------------------
def run_desktop(browser):
    bucket = {"console": [], "pageerror": [], "bad": [], "failed": []}
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)

    # ---- 1. 첫 화면: 타깃·순간 + 3대 즉시 액션 (스크롤 없이) ----
    page.goto(f"{BASE}/index.html", wait_until="networkidle")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled")
    page.wait_for_timeout(150)
    t = page.inner_text("#screen-title")
    check("desktop: 제목 표시", "온닮이" in t and "랭크 대전" in t)
    check("desktop: 타깃·순간 한 줄 (월요일 오전·소상공인·마케터)", "월요일 오전" in t and "소상공인·마케터" in t and "내 업종·경쟁 브랜드" in t)
    check("desktop: 3대 즉시 액션 버튼 3개", page.locator(".quick-actions .qa").count() == 3)
    check("desktop: 즉시 액션 라벨 ① 내 업종 1분 판도 보기", "내 업종 1분 판도 보기" in t)
    check("desktop: 즉시 액션 라벨 ② 이번 주 AI 이변 TOP", "이번 주 AI 이변 TOP" in t)
    check("desktop: 즉시 액션 라벨 ③ 5라운드 판도 대결", "5라운드 판도 대결" in t)
    vv = visible_in_viewport(page, ".quick-actions .qa")
    check(
        "desktop: 첫 화면에서 스크롤 없이 3대 액션 모두 보임",
        vv["sy"] == 0 and len(vv["out"]) == 3 and all(b["bottom"] <= vv["vh"] for b in vv["out"]) and all(b["h"] >= 44 for b in vv["out"]),
        vv,
    )
    check("desktop: 첫 화면 출처 표기", "출처: GenRank.com" in t and WEEK in t)
    check("desktop: 로딩 안내 요소 준비", page.locator("#loadState").count() == 1)
    tfull = page.inner_text("body")
    check("desktop: 정적 두루마리에 측정 주·출처", WEEK in tfull and "출처: GenRank.com" in tfull)
    page.screenshot(path=os.path.join(VERIFY, "v2_home_1280.png"))

    # ---- 1b. 이번 주 AI 이변 TOP 5 — 행마다 원문 링크 + 측정 주 ----
    movers = page.locator("#movers .mover-row")
    check("desktop: 이변 TOP 급상승 5 + 급하락 5 = 10행", movers.count() == 10, movers.count())
    mtxt = page.inner_text("#movers")
    top_up = INS["overall"]["top_up"][0]
    check("desktop: 이변 1위 실데이터(카누 ▲14, 27위→13위)", top_up["name"] in mtxt and "▲ 14" in mtxt and "27위" in mtxt and "13위" in mtxt)
    mover_links = page.eval_on_selector_all("#movers .mover-row a[href^='https://www.genrank.com/ko-kr/']", "els => els.length")
    check("desktop: 이변 10행 각각 GenRank 원문 링크(브랜드·업종)", mover_links >= 20, mover_links)
    check("desktop: 이변 각 행에 출처·측정 주", page.locator("#movers .mover-src").count() == 10 and all(WEEK in s for s in page.eval_on_selector_all("#movers .mover-src", "els => els.map(e => e.textContent)")))

    # ---- 1c. 독주 vs 춘추전국 판도 지도 ----
    check("desktop: 판도 지도 20 업종", page.locator("#landscape .land-row").count() == 20)
    check("desktop: 판도 지도 게이지 20개", page.locator("#landscape .land-gauge").count() == 20)
    land_links = page.locator("#landscape .land-row a[href^='https://www.genrank.com/ko-kr/c/']").count()
    check("desktop: 판도 지도 20행 각각 업종 원문 링크", land_links == 20, land_links)
    land_src = page.eval_on_selector_all("#landscape .land-src", "els => els.map(e => e.textContent)")
    check("desktop: 판도 지도 원문 링크에 측정 주 표기", len(land_src) == 20 and all(WEEK in s for s in land_src), land_src[:2])
    land_txt = page.inner_text("#landscape")
    check("desktop: 판도 지도에 실제 격차율(스터디카페 49.5%)", f"{ICAT['places-study-cafes']['gap12_pct']:.1f}%" in land_txt and "49.5%" in land_txt)
    check("desktop: 판정 분포(독주·경합·혼전 배지)", page.locator("#landscape .regime-badge.dominant").count() >= 1 and page.locator("#landscape .regime-badge.contest").count() >= 1 and page.locator("#landscape .regime-badge.tight").count() >= 1)

    # ---- 1d. 20개 업종 1분 인사이트 ----
    items = page.locator("#industries .rank-item")
    check("desktop: 업종 인사이트 20개", items.count() == 20, items.count())
    ins_txt = page.inner_text("#industries")
    check(
        "desktop: 카페 인사이트 실값(격차 26.36·13.4%·점유율 33.4%·경합)",
        f2(CAFE_INS["gap12"]) in ins_txt and "13.4%" in ins_txt and "33.4%" in ins_txt and "경합" in ins_txt,
    )
    check("desktop: 커피 혼전 실값(0.04점·0.1%·31.8%)", "0.04점" in ins_txt and "0.1%" in ins_txt and "31.8%" in ins_txt)
    ind_links = page.locator("#industries .rank-item a[href^='https://www.genrank.com/ko-kr/c/']").count()
    check("desktop: 업종 20개 각각 업종 원문 링크", ind_links >= 20, ind_links)
    ind_src = page.locator("#industries .rr-src").count()
    check("desktop: 업종 인사이트마다 출처·측정 주", ind_src == 20 and all(WEEK in s for s in page.eval_on_selector_all("#industries .rr-src", "els => els.map(e => e.textContent)")))
    check("desktop: 업종 인사이트에 1분 판도 브리핑 링크", page.locator("#industries a[href*='mode=brief']").count() >= 20)

    # ---- 2. 주간 점검 스탬프 (localStorage) ----
    page.click("#btnStamp")
    page.wait_for_timeout(150)
    st = storage(page, "ondarmi-rank-battle:v2:stamps")
    check("desktop: 스탬프 찍기 → localStorage에 측정 주 기록", isinstance(st, list) and WEEK in st, st)
    stamp_txt = page.inner_text("#stampBox")
    check("desktop: 스탬프 연속 카운트 표시(연속 1주)", "연속 1주" in stamp_txt, stamp_txt[:80])
    check("desktop: 홈 상단 주간 점검 요약 갱신", "이번 주 확인" in page.inner_text("#myStampShort"))
    page.reload(wait_until="networkidle")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled")
    check("desktop: 새로고침 후에도 스탬프 유지", "연속 1주" in page.inner_text("#stampBox") and "이번 주 확인" in page.inner_text("#myStampShort"))

    # ---- 3. ① 내 업종 1분 판도 → 업종 고르기 → 검색 → 빈 결과 → 초기화 ----
    page.click("#btnBrief")
    page.wait_for_selector("#screen-briefpick:not([hidden])")
    check("desktop: 업종 고르기 20개", page.locator("#briefPickGrid .pick-btn").count() == 20)
    page.fill("#briefSearch", "zzzz없는브랜드")
    page.wait_for_timeout(120)
    check("desktop: 빈 검색 결과 → 빈 결과 안내 표시", page.locator("#briefEmpty:not([hidden])").count() == 1 and "선택한 조건에 맞는 브랜드가 없어요" in page.inner_text("#briefEmpty"))
    check("desktop: 빈 결과에서 업종 목록 숨김", page.locator("#briefPickGrid .pick-btn").count() == 0)
    page.screenshot(path=os.path.join(VERIFY, "rb_briefpick_empty_1280.png"))
    page.click("[data-act='brief-reset']")
    page.wait_for_timeout(120)
    check("desktop: 초기화 버튼 → 업종 20개 복귀", page.locator("#briefPickGrid .pick-btn").count() == 20 and page.locator("#briefEmpty:not([hidden])").count() == 0)
    page.fill("#briefSearch", "모모스커피")
    page.wait_for_timeout(120)
    check("desktop: 브랜드 이름 검색 → 브랜드 히트 표시", page.locator(".brand-hit").count() >= 1 and "모모스커피" in page.inner_text("#briefHits"))
    page.fill("#briefSearch", "커피")
    page.wait_for_timeout(120)
    page.click("#briefPickGrid .pick-btn[data-cat='products-food-coffee']")
    page.wait_for_selector("#screen-brief:not([hidden])")
    page.wait_for_timeout(200)

    # ---- 3b. 1분 판도 브리핑 — 수치가 실제 응답과 일치 ----
    bt = page.inner_text("#screen-brief")
    check("desktop: 브리핑 업종 제목(커피)", "커피" in page.inner_text(".brief-title"))
    check(
        "desktop: 브리핑 격차 실값(0.04점·0.1%)",
        f2(COFFEE_INS["gap12"]) + "점" in bt and "1위의 0.1%" in bt,
        COFFEE_INS["gap12"],
    )
    check("desktop: 브리핑 점유율 실값(31.8%)", "31.8" in bt and "상위 3개 점유율" in bt)
    check("desktop: 브리핑 판정(혼전)", "혼전" in bt)
    check("desktop: 브리핑 1위·2위 실값(스타벅스 79.18 · 모모스커피 79.14)", "스타벅스" in bt and "79.18" in bt and "모모스커피" in bt and "79.14" in bt)
    check("desktop: 브리핑 출처·측정 주", "출처: GenRank.com" in bt and WEEK in bt)
    check("desktop: 브리핑 추격 난이도 5행", page.locator(".chase-row").count() == 5)
    check("desktop: 추격 난이도 실값(모모스커피 0.04점 부족·1위 대비 99.9%)", "0.04점" in page.inner_text(".chase-list") and "99.9%" in page.inner_text(".chase-list"))
    check("desktop: 브리핑 GenRank 원문 링크 3개+", page.locator("#screen-brief a[href^='https://www.genrank.com/ko-kr/']").count() >= 3)
    check("desktop: 브리핑 이어서 할 일 패널", page.locator("#screen-brief .next-actions").count() == 1 and "바로 이어서 할 일" in bt)
    page.screenshot(path=os.path.join(VERIFY, "v2_insight_result_1280.png"))

    # 관심 업종 저장 · 브랜드 북마크
    page.click(".watch-btn")
    page.wait_for_timeout(120)
    wl = storage(page, "ondarmi-rank-battle:v2:watched-categories")
    check("desktop: 관심 업종 저장 → localStorage", isinstance(wl, list) and "products-food-coffee" in wl, wl)
    check("desktop: 관심 업종 버튼 상태 aria-pressed", page.get_attribute(".watch-btn", "aria-pressed") == "true")
    page.click("#screen-brief .bm-btn >> nth=0")
    page.wait_for_timeout(120)
    bml = storage(page, "ondarmi-rank-battle:v2:bookmarks")
    check("desktop: 내 브랜드 북마크 → localStorage", isinstance(bml, list) and len(bml) == 1 and bml[0]["cat"] == "products-food-coffee", bml)
    check("desktop: 북마크 버튼 켜짐 표시", page.get_attribute("#screen-brief .bm-btn >> nth=0", "aria-pressed") == "true" and "북마크됨" in page.inner_text("#screen-brief .bm-btn >> nth=0"))

    # 1분 브리핑 문구 복사
    page.click("[data-act='copy-brief']")
    page.wait_for_timeout(250)
    check("desktop: 1분 브리핑 문구 복사 버튼 응답", len(page.inner_text("#briefCopyStatus").strip()) > 0, page.inner_text("#briefCopyStatus"))
    brief_val = page.eval_on_selector("#briefText", "e => e.value")
    check("desktop: 브리핑 문구에 측정 주·실값·출처·배포 URL", WEEK in brief_val and "0.04점" in brief_val and "GenRank.com" in brief_val and "startupinsight108-pixel.github.io/ondarmi-rank-battle" in brief_val, brief_val[:120])
    check("desktop: 브리핑 문구에 업종 원문 URL", "https://www.genrank.com/ko-kr/c/products-food-coffee" in brief_val)

    # 홈으로 → 북마크·관심 업종·점수 변화 표시
    page.click("#screen-brief [data-act='home']")
    page.wait_for_selector("#screen-title:not([hidden])")
    page.wait_for_timeout(150)
    check("desktop: 홈 '내 브랜드 북마크' 카운트 1", page.inner_text("#myBookmarkCount").strip() == "1")
    bm_txt = page.inner_text("#bookmarkList")
    check("desktop: 홈 북마크 패널에 브랜드·저장점수·지금점수·변동 표시", "스타벅스" in bm_txt and "저장 79.18점" in bm_txt and "지금 79.18점" in bm_txt and "저장 때와 같은 점수" in bm_txt, bm_txt[:160])
    check("desktop: 홈 북마크 행에 GenRank 원문 링크·측정 주", page.locator("#bookmarkList .bm-row a[href^='https://www.genrank.com/ko-kr/e/']").count() == 1 and WEEK in bm_txt)
    check("desktop: 홈 관심 업종 칩 표시", "관심 업종 1개" in bm_txt and page.locator("#bookmarkList .watch-chip").count() == 1)
    page.screenshot(path=os.path.join(VERIFY, "rb_home_bookmarks_1280.png"))

    # 새로고침 후 유지
    page.reload(wait_until="networkidle")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled")
    page.wait_for_timeout(120)
    check("desktop: 새로고침 후 북마크 유지", page.inner_text("#myBookmarkCount").strip() == "1" and page.locator("#bookmarkList .bm-row").count() == 1)
    check("desktop: 새로고침 후 관심 업종 유지", page.locator("#bookmarkList .watch-chip").count() == 1)
    check("desktop: 새로고침 후 스탬프 유지(연속 1주)", "연속 1주" in page.inner_text("#stampBox"))

    # ---- 4. 5라운드 판도 대결 → 결과 → 이어서 할 일 ----
    page.click("#btnBattle")
    tries = 0
    while True:
        tries += 1
        rounds = play_battle(page, mobile=False)
        if rounds == 5 or tries >= 8:
            break
        check(f"desktop: {tries}차 대전 조기 KO({rounds}라운드) — 결과 화면 정상 종료", page.locator("#screen-result .summary-row").count() == rounds)
        page.click('[data-act="battle"]')
        page.wait_for_selector("#battleStage .bcard")
    check("desktop: 5라운드 완주", rounds == 5, f"{rounds} rounds after {tries} tries")
    res = page.inner_text("#screen-result")
    check("desktop: 결과에 등급 표시", ("천강성" in res or "지살성" in res))
    check("desktop: 결과에 출처 표기", "출처: GenRank.com" in res)
    check("desktop: 결과 요약 5행", page.locator("#screen-result .summary-row").count() == rounds)
    share = page.eval_on_selector("#shareText", "e => e.value")
    check("desktop: 공유 문구에 GenRank.com·측정 주", "GenRank.com" in share and WEEK in share)
    check("desktop: 결과 화면 '바로 이어서 할 일' 패널", page.locator("#screen-result .next-actions").count() == 1 and "바로 이어서 할 일" in res)
    check("desktop: 결과 이어 할 일 — 내 브랜드 북마크 버튼", page.locator("#screen-result .na-card .bm-btn").count() >= 2)
    rbrief = page.eval_on_selector("#resultBriefText", "e => e.value")
    check("desktop: 결과 브리핑 문구에 측정 주·실값·출처·URL", WEEK in rbrief and "격차" in rbrief and "GenRank.com" in rbrief and "https://www.genrank.com/ko-kr/c/" in rbrief, rbrief[:160])
    check("desktop: 결과 이어 할 일 — 카테고리·브랜드 상세 링크", page.locator("#screen-result .na-links a[href^='cat/']").count() >= 1 and page.locator("#screen-result .na-links a[href^='brand/']").count() >= 1)
    check("desktop: 결과 이어 할 일 — GenRank 원문 링크", page.locator("#screen-result .na-links a[href^='https://www.genrank.com/ko-kr/c/']").count() >= 1)
    check("desktop: 결과 이어 할 일 — 다른 업종 비교 버튼", page.locator("#screen-result [data-act='briefpick']").count() >= 1)
    before_bm = len(storage(page, "ondarmi-rank-battle:v2:bookmarks") or [])
    page.click("#screen-result .na-card .bm-btn >> nth=0")
    page.wait_for_timeout(150)
    after_bm = len(storage(page, "ondarmi-rank-battle:v2:bookmarks") or [])
    check("desktop: 결과에서 북마크 추가 저장", after_bm == before_bm + 1, f"{before_bm} -> {after_bm}")
    page.click("#screen-result [data-act='copy-brief']")
    page.wait_for_timeout(250)
    check("desktop: 결과 브리핑 복사 버튼 응답", len(page.inner_text("#resultBriefCopyStatus").strip()) > 0)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(80)
    page.screenshot(path=os.path.join(VERIFY, "rb_result_1280.png"))
    page.screenshot(path=os.path.join(VERIFY, "rb_result_full_1280.png"), full_page=True)
    page.click('[data-act="copy-share"]')
    page.wait_for_timeout(200)
    check("desktop: 결과 공유 문구 복사 버튼 응답", len(page.inner_text("#copyStatus").strip()) > 0)

    # 다시 도전 버튼이 새 대전을 시작하는지
    page.click('[data-act="battle"]')
    page.wait_for_selector("#battleStage .bcard")
    check("desktop: 다시 도전 시 새 대전 시작", "제 1 라운드" in page.inner_text("#battleStage").replace("  ", " "))

    # ---- 5. 카테고리 선택전 ----
    page.goto(f"{BASE}/index.html", wait_until="networkidle")
    page.wait_for_function("() => !document.getElementById('btnDuelPick').disabled")
    page.click("#btnDuelPick")
    page.wait_for_selector("#screen-duelpick:not([hidden])")
    check("desktop: 카테고리 선택 20개", page.locator(".pick-btn").count() == 20)
    page.screenshot(path=os.path.join(VERIFY, "rb_duelpick_1280.png"))
    page.click(".pick-btn >> nth=0")
    page.wait_for_selector("#screen-duel:not([hidden])")
    qn = 0
    while qn < 7:
        qn += 1
        if page.locator("#screen-result:not([hidden])").count() > 0:
            break
        page.wait_for_selector(".duel-card:not([disabled])")
        if qn == 1:
            page.screenshot(path=os.path.join(VERIFY, "rb_duel_1280.png"))
        page.click(".duel-card >> nth=0")
        page.wait_for_selector(".duel-verdict")
        page.wait_for_timeout(750)
        v = page.inner_text(".duel-verdict")
        check(f"desktop: 선택전 {qn}문제 결과에 출처·측정 주", "출처: GenRank.com" in v and WEEK in v)
        sc = page.eval_on_selector_all(".duel-card-score", "els => els.map(e => e.textContent.trim())")
        check(f"desktop: 선택전 {qn}문제 점수 스냅샷 실값", all(s in {s for ss in NAME2SCORES.values() for s in ss} for s in sc) and len(sc) == 2, sc)
        page.click('[data-act="duel-next"]')
        page.wait_for_timeout(250)
    page.wait_for_selector("#screen-result:not([hidden])")
    rd = page.inner_text("#screen-result")
    check("desktop: 선택전 결과 등급·출처", ("천강성" in rd or "지살성" in rd) and "출처: GenRank.com" in rd)
    check("desktop: 선택전 결과에도 이어서 할 일 패널·브리핑 문구", page.locator("#screen-result .next-actions").count() == 1 and "GenRank.com" in page.eval_on_selector("#resultBriefText", "e => e.value"))
    page.screenshot(path=os.path.join(VERIFY, "rb_duel_result_1280.png"))

    # ---- 6. 딥링크 ----
    page.goto(f"{BASE}/index.html?cat=content-tv-kdramas&mode=duel", wait_until="networkidle")
    page.wait_for_selector("#screen-duel:not([hidden])")
    check("desktop: ?cat 딥링크로 K-드라마 선택전 입장", "K-드라마" in page.inner_text(".duel-cat"))

    page.goto(f"{BASE}/index.html?mode=brief&cat=places-cafes", wait_until="networkidle")
    page.wait_for_selector("#screen-brief:not([hidden])")
    btxt = page.inner_text("#screen-brief")
    check("desktop: ?mode=brief 딥링크로 카페 브리핑 입장 + 실값", "카페 및 베이커리" in page.inner_text(".brief-title") and f2(CAFE_INS["gap12"]) in btxt and "13.4%" in btxt)

    page.goto(f"{BASE}/index.html?bookmark={CAFE_TOP1['id']}&cat=places-cafes", wait_until="networkidle")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled")
    page.wait_for_timeout(200)
    bml2 = storage(page, "ondarmi-rank-battle:v2:bookmarks") or []
    check("desktop: ?bookmark= 딥링크로 브랜드 페이지에서 북마크 추가", any(b["id"] == CAFE_TOP1["id"] and b["cat"] == "places-cafes" for b in bml2), bml2[-1] if bml2 else None)
    check("desktop: ?bookmark= 처리 후 홈으로 이동", page.locator("#screen-title:not([hidden])").count() == 1)

    # ---- 7. 정적 업종 페이지 ----
    page.goto(f"{BASE}/cat/places-cafes/index.html", wait_until="networkidle")
    ch = page.inner_text("h1")
    check("desktop: 업종 페이지 h1", ch.strip() == "카페 및 베이커리", ch)
    check("desktop: 업종 페이지 표 15행", page.locator(".cat-table tbody tr").count() == 15)
    ct = page.inner_text("body")
    check("desktop: 업종 페이지 실제 점수·출처·측정 주", "컴포즈커피" in ct and "196.17" in ct and "출처: GenRank.com" in ct and WEEK in ct)
    check("desktop: 업종 페이지 1분 판도 카드", page.locator(".insight-card").count() == 1 and "26.36" in page.inner_text(".insight-card") and "33.4%" in page.inner_text(".insight-card") and "경합" in page.inner_text(".insight-card"))
    check("desktop: 업종 페이지 추격 격차 열", "추격 격차" in page.inner_text(".cat-table thead") and page.locator(".cat-table .ct-gap").count() == 14)
    check("desktop: 업종 페이지 1·2위 격차 행 실값(2위 26.36점 부족)", "26.36점 부족" in page.inner_text(".cat-table"))
    check("desktop: 업종 페이지 이번 주 변동 목록", page.locator(".insight-card .move-row").count() >= 1 and "지난주" in page.inner_text(".insight-card"))
    check("desktop: 업종 페이지 GenRank 원문 링크 15+", page.locator(".cat-table a[href^='https://www.genrank.com/ko-kr/']").count() >= 15)
    check("desktop: 업종 페이지 표 안내에 측정 주·출처", WEEK in page.inner_text(".table-note") and "출처: GenRank.com" in page.inner_text(".table-note"))
    has_meta = page.evaluate(
        "() => !!document.querySelector('meta[property=\"og:image\"]') && !!document.querySelector('meta[name=\"description\"]') && !!document.querySelector('link[rel=\"canonical\"]')"
    )
    check("desktop: 업종 페이지 메타(og:image/description/canonical)", has_meta)
    page.screenshot(path=os.path.join(VERIFY, "rb_cat_1280.png"))

    # 편의점 = 지난주 순위 없음(신규 측정) 안내가 솔직하게 표시되는지
    page.goto(f"{BASE}/cat/services-retail-convenience/index.html", wait_until="networkidle")
    check("desktop: 편의점 업종 — 지난주 순위 없음 안내", "지난주 순위가 없어" in page.inner_text(".insight-card"))

    # ---- 8. 브랜드 페이지 ----
    page.goto(f"{BASE}/brand/{CAFE_TOP1['id']}/index.html", wait_until="networkidle")
    check("desktop: 브랜드 페이지 h1", page.inner_text("h1").strip() == CAFE_TOP1["name"], page.inner_text("h1"))
    bt2 = page.inner_text("body")
    check("desktop: 브랜드 페이지 점수·출처", "196.17" in bt2 and "출처: GenRank.com" in bt2)
    check("desktop: 브랜드 페이지 1위 추격 난이도 안내", "이 업종 1위" in page.inner_text(".brand-chase"))
    check("desktop: 브랜드 페이지 GenRank 브랜드 원문 링크", page.locator(f"a[href^='https://www.genrank.com/ko-kr/e/']").count() >= 1)

    page.goto(f"{BASE}/brand/{CAFE_TOP2['id']}/index.html", wait_until="networkidle")
    bc = page.inner_text(".brand-chase")
    check("desktop: 2위 브랜드 추격 난이도 실값(26.36점 부족·86.6%)", "26.36점 부족" in bc and "86.6%" in bc, bc[:100])
    check("desktop: 브랜드 페이지 이번 주 변동 표시", page.locator(".brand-move").count() >= 1)

    # ---- 9. robots / sitemap ----
    robots = page.goto(f"{BASE}/robots.txt").text()
    check("desktop: robots Allow + noindex 없음", "Allow: /" in robots and "noindex" not in robots.lower())
    sm = page.goto(f"{BASE}/sitemap.xml").text()
    check("desktop: sitemap에 카테고리·브랜드 포함", sm.count("<url>") >= 300 and "/cat/places-cafes/" in sm)

    check("desktop: 콘솔 error/warning 0", len(bucket["console"]) == 0, bucket["console"][:5])
    check("desktop: pageerror 0", len(bucket["pageerror"]) == 0, bucket["pageerror"][:5])
    check("desktop: 4xx/5xx 응답 0", len(bucket["bad"]) == 0, bucket["bad"][:5])
    check("desktop: 요청 실패 0", len(bucket["failed"]) == 0, bucket["failed"][:5])
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 모바일 390×844
# ---------------------------------------------------------------------------
def run_mobile(browser):
    bucket = {"console": [], "pageerror": [], "bad": [], "failed": []}
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)
    page.goto(f"{BASE}/index.html", wait_until="networkidle")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled")
    page.wait_for_timeout(150)
    ov = overflow(page)
    check("mobile: 첫 화면 가로 넘침 없음", ov["sw"] <= ov["iw"] + 1, ov)
    vv = visible_in_viewport(page, ".quick-actions .qa")
    check("mobile: 스크롤 없이 3대 액션 모두 보임", vv["sy"] == 0 and len(vv["out"]) == 3 and all(b["bottom"] <= vv["vh"] for b in vv["out"]) and all(b["h"] >= 44 for b in vv["out"]), vv)
    page.screenshot(path=os.path.join(VERIFY, "v2_home_mobile_390.png"))

    # ① 1분 판도 브리핑
    page.tap("#btnBrief")
    page.wait_for_selector("#screen-briefpick:not([hidden])")
    check("mobile: 업종 고르기 20개", page.locator("#briefPickGrid .pick-btn").count() == 20)
    page.tap("#briefPickGrid .pick-btn[data-cat='places-cafes']")
    page.wait_for_selector("#screen-brief:not([hidden])")
    page.wait_for_timeout(200)
    ov2 = overflow(page)
    check("mobile: 1분 판도 브리핑 가로 넘침 없음", ov2["sw"] <= ov2["iw"] + 1, ov2)
    check("mobile: 브리핑 실값(26.36·13.4%·33.4%)", "26.36" in page.inner_text("#screen-brief") and "13.4" in page.inner_text("#screen-brief") and "33.4" in page.inner_text("#screen-brief"))
    page.screenshot(path=os.path.join(VERIFY, "rb_mobile_brief_390.png"))
    # 스크롤 아래 이어서 할 일 확인
    page.locator("#screen-brief .next-actions").scroll_into_view_if_needed()
    page.wait_for_timeout(100)
    ov3 = overflow(page)
    check("mobile: 브리핑 이어서 할 일 영역 가로 넘침 없음", ov3["sw"] <= ov3["iw"] + 1, ov3)
    page.tap("#screen-brief .bm-btn >> nth=0")
    page.wait_for_timeout(120)
    check("mobile: 터치로 북마크 저장", len(storage(page, "ondarmi-rank-battle:v2:bookmarks") or []) == 1)
    page.tap("#screen-brief [data-act='home']")
    page.wait_for_selector("#screen-title:not([hidden])")
    check("mobile: 홈 북마크 카운트 반영", page.inner_text("#myBookmarkCount").strip() == "1")

    # ③ 5라운드 판도 대결
    page.tap("#btnBattle")
    tries = 0
    while True:
        tries += 1
        rounds = play_battle(page, mobile=True, shot_prefix="rb_mobile")
        if rounds == 5 or tries >= 8:
            break
        page.tap('[data-act="battle"]')
        page.wait_for_selector("#battleStage .bcard")
    check("mobile: 5라운드 완주", rounds == 5, f"{rounds} rounds after {tries} tries")
    page.wait_for_selector("#screen-result:not([hidden])")
    ov4 = overflow(page)
    check("mobile: 결과 화면 가로 넘침 없음", ov4["sw"] <= ov4["iw"] + 1, ov4)
    check("mobile: 결과 이어서 할 일 패널", page.locator("#screen-result .next-actions").count() == 1)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(100)
    page.screenshot(path=os.path.join(VERIFY, "rb_mobile_result_390.png"))
    check("mobile: 콘솔 error/warning 0", len(bucket["console"]) == 0, bucket["console"][:5])
    check("mobile: pageerror 0", len(bucket["pageerror"]) == 0, bucket["pageerror"][:5])
    check("mobile: 4xx/5xx 응답 0", len(bucket["bad"]) == 0, bucket["bad"][:5])
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 실패 상태: 네트워크 실패(route abort)
# ---------------------------------------------------------------------------
def run_error(browser):
    bucket = {"console": [], "pageerror": [], "bad": [], "failed": []}
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)
    page.route("**/data/*.json", lambda route: route.abort())
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    page.wait_for_selector("#screen-error:not([hidden])", timeout=8000)
    et = page.inner_text("#screen-error")
    check("error: 실패 안내 문구", "네트워크 연결이나 데이터 파일을 불러오지 못했어요" in et, et[:150])
    check("error: 다시 시도 버튼", page.locator("#screen-error [data-act='retry-load']").count() == 1 and "다시 시도" in et)
    check("error: 정적 목록 바로가기 링크", page.locator("#screen-error a[href='#rankings']").count() == 1)
    check("error: 실패 중에도 정적 랭킹 20개 업종은 보임", page.locator("#rankings .rank-item").count() == 20)
    page.screenshot(path=os.path.join(VERIFY, "rb_error_1280.png"))
    page.unroute("**/data/*.json")
    page.click("#screen-error [data-act='retry-load']")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled", timeout=8000)
    check("error: 재시도 버튼으로 복구", page.locator("#screen-title:not([hidden])").count() == 1)
    # 요청 실패는 의도된 mock 이므로 failed/bad 는 검사하지 않는다
    app_errors = [c for c in bucket["console"] if c.startswith("[error]") and "Failed to load resource" not in c]
    check("error: 복구 후 콘솔 error 0 (mock 중단에 따른 리소스 실패 로그 제외)", len(app_errors) == 0, app_errors[:5])
    check("error: pageerror 0", len(bucket["pageerror"]) == 0, bucket["pageerror"][:5])
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 실패 상태: 8초 타임아웃 (응답이 오지 않음)
# ---------------------------------------------------------------------------
def run_timeout(browser):
    bucket = {"console": [], "pageerror": [], "bad": [], "failed": []}
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)
    page.route("**/data/*.json", lambda route: None)  # 영원히 응답하지 않음
    t0 = time.time()
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    page.wait_for_selector("#screen-error:not([hidden])", timeout=12000)
    elapsed = time.time() - t0
    et = page.inner_text("#screen-error")
    check("timeout: 8초 안팎에 타임아웃 오류 화면", 7.0 <= elapsed <= 11.5, round(elapsed, 1))
    check("timeout: 타임아웃 안내 문구", "8초" in et and "다시 시도" in et and "네트워크 연결이나 데이터 파일을 불러오지 못했어요" in et, et[:160])
    page.screenshot(path=os.path.join(VERIFY, "rb_timeout_1280.png"))
    page.unroute("**/data/*.json")
    page.click("#screen-error [data-act='retry-load']")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled", timeout=8000)
    check("timeout: 재시도로 복구", page.locator("#screen-title:not([hidden])").count() == 1)
    ctx.close()
    return bucket


# ---------------------------------------------------------------------------
# 느린 응답 안내 (4초 지연)
# ---------------------------------------------------------------------------
def run_slow(browser):
    bucket = {"console": [], "pageerror": [], "bad": [], "failed": []}
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    ctx.add_init_script(
        """
        window.__loadMsgs = [];
        (function poll() {
          const el = document.getElementById('loadMsg');
          if (el) {
            const t = el.textContent.trim();
            if (t && window.__loadMsgs[window.__loadMsgs.length - 1] !== t) window.__loadMsgs.push(t);
          }
          setTimeout(poll, 50);
        })();
        """
    )
    page = ctx.new_page()
    attach(page, bucket)

    calls = {"n": 0}

    def slow(route):
        calls["n"] += 1
        if calls["n"] == 1:  # 첫 요청만 4.6초 지연 (둘 다 지연하면 8초 타임아웃을 넘는다)
            time.sleep(4.6)
        route.continue_()

    page.route("**/data/*.json", slow)
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled", timeout=15000)
    msgs = page.evaluate("() => window.__loadMsgs")
    check("slow: 로딩 안내 문구가 먼저 보임", any("잠시만요, 측정 데이터를 불러오고 있어요" in m for m in msgs), msgs)
    check("slow: 4초 뒤 느린 응답 안내로 바뀜", any("평소보다 조금 느려요" in m for m in msgs), msgs)
    check("slow: 로딩 안내에 8초 타임아웃 예고", any("8초" in m for m in msgs), msgs)
    check("slow: 느린 응답 뒤 정상 로드", page.locator("#screen-title:not([hidden])").count() == 1 and page.locator("#loadState[data-state='ready']").count() == 1)
    ctx.close()
    return bucket


def main():
    srv = start_server()
    from playwright.sync_api import sync_playwright

    report = {"timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "base": BASE, "checks": checks}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            report["desktop"] = run_desktop(browser)
            report["mobile"] = run_mobile(browser)
            report["error"] = run_error(browser)
            report["timeout"] = run_timeout(browser)
            report["slow"] = run_slow(browser)
            browser.close()
    finally:
        srv.shutdown()
    report["checks"] = checks
    report["failed"] = errors_log
    with open(os.path.join(VERIFY, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"\n총 {len(checks)}개 검사 · 실패 {len(errors_log)}개")
    sys.exit(1 if errors_log else 0)


if __name__ == "__main__":
    main()
