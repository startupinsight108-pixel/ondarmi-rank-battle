#!/usr/bin/env python3
"""온닮이 랭크 대전 — Playwright 실제 클릭 검증 (데스크톱 1280×720 · 모바일 390×844)

실행: python3 tests/verify_playwright.py
결과: verify/report.json · verify/rb_*.png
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

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/tmp/syslibs/usr/lib/x86_64-linux-gnu:/workspace/tmp/chrome_libs/usr/lib/x86_64-linux-gnu")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, "verify")
os.makedirs(VERIFY, exist_ok=True)
PORT = 8793
BASE = f"http://127.0.0.1:{PORT}"

SNAP = json.load(open(os.path.join(ROOT, "data", "genrank_snapshot.json"), encoding="utf-8"))
WEEK = SNAP["week_start"]
NAME2SCORES = {}
for c in SNAP["categories"]:
    for r in c["rankings"]:
        NAME2SCORES.setdefault(r["name"], set()).add(f"{Decimal(str(float(r['score']))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}")
BRAND_ID = SNAP["categories"][0]["rankings"][0]["id"]
BRAND_NAME = SNAP["categories"][0]["rankings"][0]["name"]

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
    page.on("console", lambda m: bucket["console"].append(f"[{m.type}] {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: bucket["pageerror"].append(str(e)))
    page.on("response", lambda r: bucket["bad"].append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.on("requestfailed", lambda r: bucket["failed"].append(f"{r.url} {r.failure}"))


def overflow(page):
    return page.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")


def play_battle(page, mobile=False, shot_prefix="rb"):
    """5라운드 대장전 클릭 완주. 반환: 라운드 수"""
    page.wait_for_selector("#screen-battle:not([hidden])")
    page.wait_for_selector("#battleStage .bcard")
    check(f"{shot_prefix}: 카드 3장 배치", page.locator("#battleStage .bcard").count() == 3)
    check(f"{shot_prefix}: 라이벌 카드 비공개", page.locator("#rivalCard.is-back").count() == 1)
    check(f"{shot_prefix}: 전술 버튼 2개", page.locator(".tactic-btn").count() == 2)
    check(f"{shot_prefix}: 화면에 '출처: GenRank.com'", "출처: GenRank.com" in page.inner_text(".topbar"))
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
        # 전술 선택 (홀수 라운드 기세 몰기, 짝수 라운드 방어 예측)
        tactic = "attack" if rounds % 2 == 1 else "defend"
        page.click(f'.tactic-btn[data-tactic="{tactic}"]')
        is_on = page.eval_on_selector(f'.tactic-btn[data-tactic="{tactic}"]', "e => e.classList.contains('is-on')")
        check(f"{shot_prefix}: {rounds}라운드 전술 선택({tactic})", is_on)
        page.click("#battleStage .bcard >> nth=0")
        page.wait_for_selector("#battleReveal:not([hidden])")
        page.wait_for_timeout(820)  # 점수 카운트 업 완료 대기

        rev = page.inner_text("#battleReveal")
        check(f"{shot_prefix}: {rounds}라운드 결과에 출처 표기", "출처: GenRank.com" in rev)
        check(f"{shot_prefix}: {rounds}라운드 결과에 측정 주", WEEK in rev)
        links = page.eval_on_selector_all(
            "#battleReveal a[href^='https://www.genrank.com/ko-kr/']",
            "els => els.map(a => ({href: a.href, t: a.target, r: a.rel}))",
        )
        check(f"{shot_prefix}: {rounds}라운드 GenRank 원문 링크 3개+", len(links) >= 3, len(links))
        check(
            f"{shot_prefix}: {rounds}라운드 링크 새 창+noopener",
            all(l["t"] == "_blank" and "noopener" in (l["r"] or "") for l in links),
        )
        # 실제 점수 검증: vs-col의 브랜드명+점수가 스냅샷과 일치하는지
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


def run_desktop(browser):
    bucket = {"console": [], "pageerror": [], "bad": [], "failed": []}
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)

    # ---- 1. 첫 화면 ----
    page.goto(f"{BASE}/index.html", wait_until="networkidle")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled")
    t = page.inner_text("body")
    check("desktop: 제목 표시", "온닮이" in t and "랭크 대전" in t)
    check("desktop: 부제 표시", "AI 6곳의 왕좌를 걸고 펼쳐지는 5라운드 브랜드 승부" in t)
    check("desktop: 첫 화면 출처 표기", "출처: GenRank.com" in t and WEEK in t)
    check("desktop: 모드 버튼 2개", page.locator(".mode-btn").count() == 2)
    check("desktop: 정적 랭킹 20개 카테고리", page.locator(".rank-list li").count() == 20)
    check("desktop: 측정 주 표시", WEEK in page.inner_text("#rankings"))
    check("desktop: 정적 랭킹에 1위 브랜드 실값", "컴포즈커피" in page.inner_text("#rankings") and "196.17" in page.inner_text("#rankings"))
    page.screenshot(path=os.path.join(VERIFY, "rb_title_1280.png"))

    # ---- 2. 5라운드 대장전 (조기 KO가 나면 다시 도전해 5라운드 완주까지) ----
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
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(80)
    page.screenshot(path=os.path.join(VERIFY, "rb_result_1280.png"))
    page.screenshot(path=os.path.join(VERIFY, "rb_result_full_1280.png"), full_page=True)
    page.click('[data-act="copy-share"]')
    page.wait_for_timeout(200)
    check("desktop: 복사 버튼 응답", len(page.inner_text("#copyStatus").strip()) > 0, page.inner_text("#copyStatus"))

    # 다시 도전 버튼이 새 대전을 시작하는지
    page.click('[data-act="battle"]')
    page.wait_for_selector("#battleStage .bcard")
    check("desktop: 다시 도전 시 새 대전 시작", "제 1 라운드" in page.inner_text("#battleStage").replace("  ", " "))

    # ---- 3. 카테고리 선택전 ----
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
    page.screenshot(path=os.path.join(VERIFY, "rb_duel_result_1280.png"))

    # ---- 4. 카테고리 페이지에서 바로 입장 (?cat=&mode=duel) ----
    page.goto(f"{BASE}/index.html?cat=content-tv-kdramas&mode=duel", wait_until="networkidle")
    page.wait_for_selector("#screen-duel:not([hidden])")
    check("desktop: ?cat 딥링크로 K-드라마 선택전 입장", page.inner_text(".duel-cat").strip() == "K-드라마")

    # ---- 5. 정적 카테고리 페이지 ----
    page.goto(f"{BASE}/cat/places-cafes/index.html", wait_until="networkidle")
    ch = page.inner_text("h1")
    check("desktop: 카테고리 페이지 h1", ch.strip() == "카페 및 베이커리", ch)
    check("desktop: 카테고리 표 15행", page.locator(".cat-table tbody tr").count() == 15)
    ct = page.inner_text("body")
    check("desktop: 카테고리 페이지 실제 점수·출처·측정 주", "컴포즈커피" in ct and "196.17" in ct and "출처: GenRank.com" in ct and WEEK in ct)
    check("desktop: 카테고리 페이지 GenRank 원문 링크", page.locator(".cat-table a[href^='https://www.genrank.com/ko-kr/']").count() >= 15)
    has_meta = page.evaluate(
        "() => !!document.querySelector('meta[property=\"og:image\"]') && !!document.querySelector('meta[name=\"description\"]') && !!document.querySelector('link[rel=\"canonical\"]')"
    )
    check("desktop: 카테고리 페이지 메타(og:image/description/canonical)", has_meta)
    page.screenshot(path=os.path.join(VERIFY, "rb_cat_1280.png"))

    # ---- 6. 브랜드 페이지 ----
    page.goto(f"{BASE}/brand/{BRAND_ID}/index.html", wait_until="networkidle")
    check("desktop: 브랜드 페이지 h1", page.inner_text("h1").strip() == BRAND_NAME, page.inner_text("h1"))
    bt = page.inner_text("body")
    check("desktop: 브랜드 페이지 점수·출처", "196.17" in bt and "출처: GenRank.com" in bt)

    # ---- 7. robots / sitemap ----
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


def run_mobile(browser):
    bucket = {"console": [], "pageerror": [], "bad": [], "failed": []}
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR"
    )
    page = ctx.new_page()
    attach(page, bucket)
    page.goto(f"{BASE}/index.html", wait_until="networkidle")
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled")
    ov = overflow(page)
    check("mobile: 첫 화면 가로 넘침 없음", ov["sw"] <= ov["iw"] + 1, ov)
    page.screenshot(path=os.path.join(VERIFY, "rb_mobile_390.png"))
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
    ov2 = overflow(page)
    check("mobile: 결과 화면 가로 넘침 없음", ov2["sw"] <= ov2["iw"] + 1, ov2)
    page.screenshot(path=os.path.join(VERIFY, "rb_mobile_result_390.png"))
    check("mobile: 콘솔 error/warning 0", len(bucket["console"]) == 0, bucket["console"][:5])
    check("mobile: pageerror 0", len(bucket["pageerror"]) == 0, bucket["pageerror"][:5])
    check("mobile: 4xx/5xx 응답 0", len(bucket["bad"]) == 0, bucket["bad"][:5])
    ctx.close()
    return bucket


def run_error(browser):
    bucket = {"console": [], "pageerror": [], "bad": [], "failed": []}
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR")
    page = ctx.new_page()
    attach(page, bucket)
    page.route("**/data/genrank_snapshot.json", lambda route: route.abort())
    page.goto(f"{BASE}/index.html", wait_until="domcontentloaded")
    page.wait_for_selector("#screen-error:not([hidden])", timeout=8000)
    et = page.inner_text("#screen-error")
    check("error: 오류 화면 표시", "불러오지 못했습니다" in et and "다시 시도" in et, et[:120])
    page.screenshot(path=os.path.join(VERIFY, "rb_error_1280.png"))
    page.unroute("**/data/genrank_snapshot.json")
    page.click('[data-act="retry-load"]')
    page.wait_for_function("() => !document.getElementById('btnBattle').disabled", timeout=8000)
    check("error: 재시도 버튼으로 복구", page.locator("#screen-title:not([hidden])").count() == 1)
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
