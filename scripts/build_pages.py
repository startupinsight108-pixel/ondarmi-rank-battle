#!/usr/bin/env python3
"""data/genrank_snapshot.json -> v2.0 정적 HTML / sitemap / robots / _headers + data/insights.json 생성.

사용:
    python3 scripts/build_pages.py

생성물:
    index.html                     v2.0 본체 + JS 없이도 읽히는 1분 판도 두루마리(이변 TOP·판도 지도·업종별 인사이트·북마크·스탬프)
    cat/{key}/index.html           업종별 정적 페이지 (20개) — 1분 판도 + 격차·추격 난이도·이번 주 변동
    brand/{id}/index.html          브랜드별 정적 페이지 (292개) — 순위·점수·추격 난이도·변동·원문 링크
    data/insights.json             실제 API 응답에서 자동 계산한 파생 지표(JS가 그대로 사용)
    sitemap.xml · robots.txt · _headers
"""
from __future__ import annotations

import html
import json
import os
import shutil
import sys
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import insights as INS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAP_PATH = os.path.join(ROOT, "data", "genrank_snapshot.json")
INS_PATH = os.path.join(ROOT, "data", "insights.json")
SITE_URL = "https://startupinsight108-pixel.github.io/ondarmi-rank-battle"
VERSION = "v3.1"
GAUGE_MAX = 50.0  # 판도 게이지 눈금 최대(격차율 %)

esc = html.escape


def f2(x) -> str:
    """게임(JS)과 같은 반올림 규칙(소수 셋째 자리에서 half-up)으로 표시한다."""
    d = Decimal(str(float(x))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{d:,.2f}"


def load_snapshot() -> dict:
    with open(SNAP_PATH, encoding="utf-8") as f:
        snap = json.load(f)
    for c in snap.get("categories", []):
        c["rankings"] = [r for r in c.get("rankings", []) if r.get("score") is not None]
    return snap


def gauge_html(pct: float, code: str, label: str, big: bool = False) -> str:
    """0~50% 눈금의 순수 CSS 막대. 왼쪽 0~5% 혼전, 5~20% 경합, 20~50% 독주 구간."""
    frac = max(0.0, min(99.2, pct / GAUGE_MAX * 100))
    cls = "land-gauge big" if big else "land-gauge"
    return (
        f'<div class="{cls}" role="img" aria-label="{esc(label)}">'
        f'<span class="lg-zone z-tight" style="width:{5 / GAUGE_MAX * 100:.1f}%"></span>'
        f'<span class="lg-zone z-contest" style="width:{(20 - 5) / GAUGE_MAX * 100:.1f}%"></span>'
        f'<span class="lg-zone z-dominant" style="width:{(GAUGE_MAX - 20) / GAUGE_MAX * 100:.1f}%"></span>'
        f'<span class="lg-fill {esc(code)}" style="width:{frac:.1f}%"></span>'
        f'<span class="lg-mark {esc(code)}" style="left:{frac:.1f}%"></span>'
        "</div>"
    )


def regime_badge(rc: dict) -> str:
    return f'<span class="regime-badge {esc(rc["regime_code"])}" title="1·2위 격차율 {rc["gap12_pct"]:.1f}% · 상위 3개 점유율 {rc["top3_share_pct"]:.1f}%">{esc(rc["regime"])}</span>'


def move_cell(delta) -> str:
    if delta is None:
        return '<span class="mv mv-new">신규</span>'
    if delta > 0:
        return f'<span class="mv mv-up">▲ {delta}</span>'
    if delta < 0:
        return f'<span class="mv mv-down">▼ {-delta}</span>'
    return '<span class="mv mv-same">–</span>'


def previous_cell(rank: int, prev, prev_available: bool = True) -> str:
    if not prev_available:
        return '<span class="mv mv-same" title="지난주 순위 없음">–</span>'
    if prev is None:
        return '<span class="mv mv-new">신규</span>'
    return move_cell(int(prev) - int(rank))


def head(title: str, desc: str, canonical: str, extra_head: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="온닮이 랭크 대전">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{SITE_URL}/assets/og/og-cover.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{SITE_URL}/assets/og/og-cover.png">
<meta name="theme-color" content="#15110c">
<link rel="icon" href="{{ROOT}}assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{{ROOT}}assets/css/game.css">
{extra_head}
</head>"""


def topbar(root_prefix: str, week: str) -> str:
    return f"""<header class="topbar">
  <a class="brand" href="{root_prefix}index.html" aria-label="온닮이 랭크 대전 홈">
    <span class="brand-seal" aria-hidden="true">랭</span>
    <span class="brand-name">온닮이 랭크 대전</span>
  </a>
  <p class="source-badge">출처: GenRank.com · <strong>{esc(week)}</strong> 주 측정</p>
</header>"""


def footer(root_prefix: str, snap: dict) -> str:
    week = snap.get("week_start", "")
    meth = snap.get("methodology_version", "")
    fdate = (snap.get("fetched_at") or "")[:10]
    return f"""<footer class="site-footer">
  <p class="foot-src">출처: GenRank.com · 측정 주 {esc(week)} (방법론 v{esc(str(meth))}) · 데이터 기준일 {esc(fdate)}</p>
  <p class="foot-note">GenRank.com 점수는 AI 서비스 6곳(ChatGPT · 네이버 AI 브리핑 · 네이버 AI탭 · Claude · Gemini · 구글 AI 개요)의 답변에 브랜드가 언급된 정도를 정리한 AI 추천 순위입니다. 품질 순위나 판매 순위가 아닙니다. 화면의 격차·점유율·변동·추격 난이도는 이 응답의 점수·순위에서 자동 계산한 파생 지표입니다.</p>
  <p class="foot-credit">제작 존킴(Johnkim) · 온닮이 랭크 대전 {VERSION} · <a href="{root_prefix}index.html">게임 홈</a> · <a href="{root_prefix}index.html#rankings">이번 주 판도</a> · <a href="https://www.genrank.com/ko-kr" target="_blank" rel="noopener">GenRank.com</a></p>
</footer>"""


# ----------------------------------------------------------------------------
# 루트 index.html
# ----------------------------------------------------------------------------
def build_root(snap: dict, ins: dict) -> str:
    week = snap.get("week_start", "")
    prev = snap.get("previous_week", "")
    meth = snap.get("methodology_version", "")
    fdate = (snap.get("fetched_at") or "")[:10]
    cats = snap["categories"]
    rc_by_key = {c["key"]: c for c in ins["categories"]}
    o = ins["overall"]
    card_count = o["card_count"]
    brand_count = o["brand_count"]

    # ---- 헤드라인 (실제 수치 자동 생성)
    headlines = "\n".join(f'      <li>{esc(h)}</li>' for h in o["headlines"])

    # ---- 이번 주 AI 이변 TOP (급상승 5 · 급하락 5)
    def mover_rows(items: list[dict], up: bool) -> str:
        rows = []
        for m in items:
            d = m["delta"]
            cls = "up" if up else "down"
            arrow = f"▲ {d}" if up else f"▼ {-d}"
            rows.append(
                f'<li class="mover-row">'
                f'<span class="mover-delta {cls}">{arrow}</span>'
                f'<span class="mover-main">'
                f'<a class="mover-name" href="brand/{esc(m["id"])}/index.html">{esc(m["name"])}</a>'
                f'<span class="mover-cat"><a href="cat/{esc(m["cat_key"])}/index.html">{esc(m["cat_name"])}</a></span>'
                f'<span class="mover-pos">지난주 <b>{m["previous_rank"]}위</b> → 이번 주 <b>{m["rank"]}위</b> · {f2(m["score"])}점</span>'
                f'<span class="mover-src">출처: GenRank.com · {esc(week)} · '
                f'<a href="{esc(m["url"])}" target="_blank" rel="noopener">브랜드 원문</a> · '
                f'<a href="{esc(m["cat_url"])}" target="_blank" rel="noopener">업종 원문</a></span>'
                f'</span></li>'
            )
        return "\n".join(rows)

    movers_html = (
        f'<div class="movers-col"><h4 class="movers-h up">급상승 TOP 5</h4><ol class="movers-list">{mover_rows(o["top_up"], True)}</ol></div>'
        f'<div class="movers-col"><h4 class="movers-h down">급하락 TOP 5</h4><ol class="movers-list">{mover_rows(o["top_down"], False)}</ol></div>'
    )

    # ---- 독주 vs 춘추전국 판도 지도 (격차율 큰 순)
    land_rows = []
    for rc in sorted(ins["categories"], key=lambda x: -x["gap12_pct"]):
        label = f'{rc["name_ko"]} 1·2위 격차율 {rc["gap12_pct"]:.1f}%, 판정 {rc["regime"]}'
        gauge = gauge_html(rc["gap12_pct"], rc["regime_code"], label)
        land_rows.append(
            f'<li class="land-row">'
            f'<div class="land-head">'
            f'<a class="land-name" href="cat/{esc(rc["key"])}/index.html">{esc(rc["name_ko"])}</a>'
            f"{regime_badge(rc)}"
            f'<span class="land-val"><b>{rc["gap12_pct"]:.1f}%</b> 1·2위 격차 {f2(rc["gap12"])}점</span>'
            f'<span class="land-lead">1위 <a href="brand/{esc(rc["top1"]["id"])}/index.html">{esc(rc["top1"]["name"])}</a> <b>{f2(rc["top1"]["score"])}</b></span>'
            f'<span class="land-share">상위 3개 점유율 {rc["top3_share_pct"]:.1f}%</span>'
            f'<a class="land-src" href="{esc(rc["url"])}" target="_blank" rel="noopener">GenRank 원문 · {esc(week)}</a>'
            f"</div>"
            f"{gauge}"
            f"</li>"
        )
    land_html = "\n".join(land_rows)

    # ---- 20개 업종 1분 인사이트
    rows = []
    for c in cats:
        rc = rc_by_key[c["key"]]
        top3 = " · ".join(
            f'<span class="rr-t">{r["rank"]} {esc(r["name"])} <b>{f2(r["score"])}</b></span>' for r in c["rankings"][:3]
        )
        rows.append(
            f'<li class="rank-item">'
            f'<a class="rank-row" href="cat/{esc(c["key"])}/index.html">'
            f'<span class="rr-name">{esc(c["name_ko"])}</span>'
            f'<span class="rr-top">{top3}</span>'
            f'<span class="rr-go" aria-hidden="true">›</span></a>'
            f'<p class="rr-insight">{regime_badge(rc)} {esc(rc["insight"])}</p>'
            f'<p class="rr-src">출처: GenRank.com · 측정 주 {esc(week)} · '
            f'<a href="index.html?mode=brief&amp;cat={esc(c["key"])}">1분 판도 브리핑 열기</a> · '
            f'<a href="{esc(c["url"])}" target="_blank" rel="noopener">업종 원문</a> · '
            f'<a href="brand/{esc(rc["top1"]["id"])}/index.html">{esc(rc["top1"]["name"])} 페이지</a> · '
            f'<a href="cat/{esc(c["key"])}/index.html">격차·추격 표 보기</a></p>'
            f"</li>"
        )
    rank_list = "\n".join(rows)

    snapshot_json = json.dumps(snap, ensure_ascii=False, separators=(",", ":"))
    snapshot_json = snapshot_json.replace("</", "<\\/")

    desc = (
        f"오늘 날씨(Open-Meteo 실시간) × GenRank.com AI 추천 랭킹으로 30초 만에 3단계 코스를 짜 주는 플래너. "
        f"기온·강수확률로 비·눈/한파/무더위/쾌적 야외 모드를 판정해 측정 주 {week} 실제 20개 업종의 1~3위 브랜드로 "
        f"코스를 만들고, .ics 캘린더 저장·네이버지도/카카오맵 링크·1080×1080 공유 카드 PNG까지 바로 내려받습니다. 출처: GenRank.com."
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "온닮이 랭크 대전",
        "alternateName": "Ondarmi Rank Battle — 오늘 날씨 × AI 추천 코스 플래너",
        "url": SITE_URL + "/",
        "description": desc,
        "inLanguage": "ko",
        "applicationCategory": "LifestyleApplication, TravelApplication, GameApplication",
        "operatingSystem": "웹 브라우저",
        "image": SITE_URL + "/assets/og/og-cover.png",
        "author": {"@type": "Person", "name": "존킴(Johnkim)"},
        "isBasedOn": [
            {"@type": "Dataset", "name": "GenRank.com API v2 주간 랭킹", "url": "https://www.genrank.com"},
            {"@type": "Dataset", "name": "Open-Meteo 날씨 예보 API", "url": "https://open-meteo.com"},
        ],
    }
    extra = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'

    page = head(
        f"온닮이 랭크 대전 {VERSION} — 오늘 날씨 × AI 추천 코스 플래너 (GenRank.com × Open-Meteo)",
        desc,
        SITE_URL + "/",
        extra,
    )
    page += f"""
<body class="page-root">
<a class="skip-link" href="#planner">오늘 날씨 코스 플래너로 건너뛰기</a>
{topbar("", week)}
<nav class="subnav" aria-label="화면 이동">
  <a href="#planner" data-goto="planner" class="is-on">오늘 코스 플래너</a>
  <a href="#weekly" data-goto="weekly">이번 주 판도</a>
  <a href="#movers" data-goto="movers">이변 TOP</a>
  <a href="#landscape" data-goto="landscape">판도 지도</a>
  <a href="#courses" data-goto="courses">코스 보관함</a>
  <a href="#bookmarks" data-goto="bookmarks">내 북마크</a>
</nav>

<main id="main">
  <!-- ① v3.1 첫 화면: 오늘 날씨 × AI 추천 코스 플래너 (히어로·1순위 플로우) -->
  <section id="screen-title" class="screen planner-screen" aria-labelledby="gameTitle">
    <div class="planner-hero" id="planner">
      <div class="planner-copy">
        <p class="kicker">Open-Meteo 실시간 날씨 × GenRank.com AI 추천 랭킹 · 측정 주 {esc(week)}</p>
        <h1 id="gameTitle"><span class="t-main">오늘 날씨</span> <span class="t-x" aria-hidden="true">×</span> <span class="t-sub">AI 추천 코스</span></h1>
        <p class="planner-tagline">온닮이 랭크 대전 {VERSION} · 실시간 날씨 연동 플래너</p>
        <p class="target-line">비 오거나 영하로 떨어진 금요일 밤, 내일 주말에 <b>연인·친구와 어디 가서 뭘 먹고 볼지</b> 30초 만에 정하고 <b>단톡방에 공유</b>하려는 2030을 위한 플래너입니다.</p>
        <ol class="planner-steps" aria-label="30초 코스 흐름">
          <li>지역·날짜·동행 고르기</li>
          <li>오늘 날씨에 맞는 3단계 코스 받기</li>
          <li>.ics 캘린더 · 지도 링크 · 공유 카드 PNG</li>
        </ol>
      </div>
      <div class="planner-panel" aria-label="오늘의 코스 조건">
        <div class="weather-card" id="weatherCard" data-state="loading">
          <div class="wc-top">
            <span class="wc-kicker">오늘 날씨 · Open-Meteo</span>
            <span class="wc-mode" id="wcMode">날씨 불러오는 중…</span>
          </div>
          <div class="wc-main">
            <span class="wc-temp" id="wcTemp">–°</span>
            <span class="wc-info">
              <span class="wc-line1"><b class="wc-city" id="wcCity">서울</b> · <span id="wcCond">오늘 날씨를 불러오고 있어요…</span></span>
              <span class="wc-range" id="wcRange"></span>
            </span>
          </div>
          <p class="wc-why" id="wcWhy">날씨를 불러오는 대로 오늘 날씨에 맞는 3단계 코스를 만들어 드려요.</p>
          <p class="wc-note" id="wcNote" hidden></p>
          <div class="wc-state" id="weatherState" role="status" aria-live="polite"></div>
        </div>
        <div class="p-row p-region">
          <span class="p-label" id="lblCity">지역</span>
          <div class="chips chips-scroll" id="cityChips" role="group" aria-labelledby="lblCity"></div>
        </div>
        <div class="p-row">
          <span class="p-label" id="lblDate">날짜</span>
          <div class="chips" id="dateChips" role="group" aria-labelledby="lblDate"></div>
        </div>
        <div class="p-row">
          <span class="p-label" id="lblSlot">일정</span>
          <div class="chips" id="slotChips" role="group" aria-labelledby="lblSlot"></div>
        </div>
        <div class="p-row">
          <span class="p-label" id="lblComp">동행</span>
          <div class="chips" id="compChips" role="group" aria-labelledby="lblComp"></div>
        </div>
        <div class="p-cta">
          <button class="btn btn-primary btn-course" id="btnMakeCourse" type="button" disabled>30초 코스 만들기</button>
          <span class="p-cta-note" id="ctaNote">날씨를 불러오는 중이에요… 잠시만요.</span>
        </div>
      </div>
    </div>
  </section>

  <!-- ①-b v3.1 오늘의 AI 추천 코스 결과 -->
  <section id="screen-course" class="screen course-screen" hidden aria-label="오늘의 AI 추천 코스"></section>

  <!-- ② 5라운드 대장전 -->
  <section id="screen-battle" class="screen battle-screen" hidden aria-label="5라운드 판도 대결">
    <div class="battle-hud" id="battleHud"></div>
    <div class="battle-stage" id="battleStage"></div>
    <div class="reveal-panel" id="battleReveal" hidden></div>
  </section>

  <!-- ③ 결과 -->
  <section id="screen-result" class="screen result-screen" hidden aria-label="대전 결과"></section>

  <!-- ④ 내 업종 1분 판도 — 업종 고르기 -->
  <section id="screen-briefpick" class="screen duelpick-screen" hidden aria-label="업종 고르기"></section>

  <!-- ⑤ 1분 판도 브리핑 -->
  <section id="screen-brief" class="screen brief-screen" hidden aria-label="1분 판도 브리핑"></section>

  <!-- ⑥ 카테고리 선택전 -->
  <section id="screen-duelpick" class="screen duelpick-screen" hidden aria-label="카테고리 선택"></section>
  <section id="screen-duel" class="screen duel-screen" hidden aria-label="카테고리 선택전"></section>

  <!-- 오류 -->
  <section id="screen-error" class="screen error-screen" hidden aria-label="데이터 오류"></section>

  <!-- 정적 SEO: JS 없이도 읽히는 이번 주 판도 두루마리 -->
  <section id="rankings" class="rankings" aria-labelledby="rankingsTitle">
    <div class="rankings-inner">
      <header class="rankings-head" id="weekly">
        <p class="rankings-kicker">GENRANK.COM WEEKLY RANKINGS · {esc(week)} 주 · 1분 판도 브리핑</p>
        <h2 id="rankingsTitle">이번 주 AI 추천 판도 <span>20개 업종 · 측정 주 {esc(week)}</span></h2>
        <p class="rankings-desc">이 두루마리 하나로 이번 주 홍보 전략의 근거를 잡습니다. GenRank.com API v2 실응답의 점수·순위·지난주 순위만으로 ① 전주 대비 이변 ② 독주·경합·혼전 판정 ③ 상위 3개 점유율 ④ 추격 난이도를 자동 계산했습니다. 지어낸 수치는 없습니다.</p>
        <ul class="headline-list">
{headlines}
        </ul>
        <p class="rankings-meta">측정 주 {esc(week)} (이전 주 {esc(prev)}) · 방법론 v{esc(str(meth))} · 데이터 기준일 {esc(fdate)} · 업종 {len(cats)}개 · 브랜드 {brand_count}곳 · 카드 {card_count}장 · 판정 분포 독주 {o["regime_counts"]["독주"]} · 경합 {o["regime_counts"]["경합"]} · 혼전 {o["regime_counts"]["혼전"]} (평균 격차율 {o["avg_gap_pct"]:.1f}%)</p>
        <div class="quick-actions" role="group" aria-label="이번 주 판도 도구 — 3대 즉시 액션">
          <button class="qa qa-brief" id="btnBrief" type="button">
            <span class="qa-no" aria-hidden="true">①</span>
            <span class="qa-txt"><span class="qa-name">내 업종 1분 판도 보기</span><span class="qa-desc">업종 고르기 → 1·2위 격차 · 독주 지수 · 이변 + 복사용 브리핑</span></span>
          </button>
          <a class="qa qa-movers" id="lnkMovers" href="#movers">
            <span class="qa-no" aria-hidden="true">②</span>
            <span class="qa-txt"><span class="qa-name">이번 주 AI 이변 TOP</span><span class="qa-desc">지난주 대비 급상승 ▲ · 급하락 ▼ 5곳</span></span>
          </a>
          <button class="qa qa-battle" id="btnBattle" type="button">
            <span class="qa-no" aria-hidden="true">③</span>
            <span class="qa-txt"><span class="qa-name">5라운드 판도 대결</span><span class="qa-desc">실제 점수 카드로 판도를 익히고, 결과에서 바로 북마크·브리핑</span></span>
          </button>
        </div>
        <div class="load-state" id="loadState" role="status" aria-live="polite">
          <span class="spinner" aria-hidden="true"></span>
          <span id="loadMsg">잠시만요, 측정 데이터를 불러오고 있어요…</span>
          <button class="btn btn-sm" id="btnRetryLoad" type="button" hidden>다시 시도</button>
        </div>
        <div class="my-bar" aria-label="내 점검 현황">
          <a class="my-chip" href="#bookmarks"><span class="my-chip-k">내 브랜드 북마크</span> <b id="myBookmarkCount">0</b><span class="my-chip-u">곳</span></a>
          <a class="my-chip" href="#stamp"><span class="my-chip-k">주간 점검</span> <b id="myStampShort">이번 주 –</b></a>
          <button class="link-btn" id="btnDuelPick" type="button">도전! 카테고리 선택전 (5문제)</button>
        </div>
        <p class="title-foot" id="titleFoot">데이터 출처: GenRank.com · 데이터 기준일 {esc(fdate)} · 측정 주 {esc(week)} (방법론 v{esc(str(meth))}) · 브랜드 카드 {card_count}장 · <a href="#industries">이번 주 판도 20개 업종 보기</a></p>
      </header>

      <!-- A. 이번 주 AI 이변 TOP -->
      <section id="movers" class="scroll-sec" aria-labelledby="moversTitle">
        <h3 id="moversTitle" class="scroll-h">이번 주 AI 이변 TOP 5 <span>지난주 순위 − 이번 주 순위 · 상위 15개 안에서 관측</span></h3>
        <div class="movers-grid">
{movers_html}
        </div>
        <p class="scroll-note">기준: 상위 15개에 든 브랜드의 지난주 순위(<code>previous_rank</code>)와 이번 주 순위(<code>rank</code>) 차이입니다. 상위 15개 밖으로 빠진 브랜드는 이 데이터에 없어 하락은 상위 15개 안에서 관측된 변동만 셉니다. 편의점 업종은 지난주 순위가 없어(이번 주 첫 측정) 변동에서 제외했습니다. 이번 주 전체 변동: 상승 {o["counts"]["up"]}곳 · 하락 {o["counts"]["down"]}곳 · 변동 없음 {o["counts"]["same"]}곳 · 신규 진입 {o["counts"]["new"]}곳. 출처: GenRank.com · 측정 주 {esc(week)}.</p>
      </section>

      <!-- A-2. v3.1 내가 만든 코스 보관함 (localStorage · JS가 채움) -->
      <section id="courses" class="scroll-sec panel-courses" aria-labelledby="coursesTitle">
        <h3 id="coursesTitle" class="scroll-h">내가 만든 코스 보관함 <span>이 브라우저에 저장 · 눌러서 다시 열기</span></h3>
        <div id="courseArchive" class="archive-list" aria-live="polite">
          <p class="archive-empty">아직 만든 코스가 없어요. 위 <b>30초 코스 만들기</b>를 누르면 날씨·날짜·동행별로 만든 코스가 여기에 쌓이고, 날씨가 바뀐 뒤에도 다시 열어볼 수 있습니다.</p>
        </div>
        <p class="scroll-note">코스 보관함은 이 브라우저(localStorage)에만 최근 12개까지 저장됩니다. 각 코스의 점수·순위는 만든 날의 GenRank.com 측정 주 {esc(week)} 값 그대로입니다.</p>
      </section>

      <!-- B. 독주 vs 춘추전국 판도 지도 -->
      <section id="landscape" class="scroll-sec" aria-labelledby="landscapeTitle">
        <h3 id="landscapeTitle" class="scroll-h">독주 vs 춘추전국 판도 지도 <span>1·2위 격차율 0~50% 눈금 · 격차 큰 순</span></h3>
        <p class="legend"><span class="regime-badge dominant">독주</span> 격차율 20% 이상 또는 상위 3개 점유율 50% 이상 <span class="legend-sep"></span> <span class="regime-badge contest">경합</span> 그 밖 <span class="legend-sep"></span> <span class="regime-badge tight">혼전</span> 격차율 5% 미만이면서 점유율 40% 미만</p>
        <ol class="land-list">
{land_html}
        </ol>
        <p class="scroll-note">격차율 = (1위 점수 − 2위 점수) ÷ 1위 점수 × 100 · 상위 3개 점유율 = 상위 3개 점수 합 ÷ 상위 15개 점수 합 × 100. 막대는 왼쪽부터 혼전(0~5%) · 경합(5~20%) · 독주(20~50%) 구간이며 마커가 이번 주 격차율입니다. 출처: GenRank.com · 측정 주 {esc(week)}.</p>
      </section>

      <!-- C. 20개 업종 1분 인사이트 -->
      <section id="industries" class="scroll-sec" aria-labelledby="industriesTitle">
        <h3 id="industriesTitle" class="scroll-h">20개 업종 1분 인사이트 <span>업종 이름을 누르면 격차·추격 난이도·이번 주 변동 표</span></h3>
        <ul class="rank-list">
{rank_list}
        </ul>
      </section>

      <!-- D. 내 브랜드 북마크 -->
      <section id="bookmarks" class="scroll-sec panel-bookmarks" aria-labelledby="bookmarksTitle">
        <h3 id="bookmarksTitle" class="scroll-h">내 브랜드 북마크 <span>다음 주 측정 때 점수·순위 변화를 여기서 바로 확인</span></h3>
        <div id="bookmarkList" class="bm-list" aria-live="polite">
          <p class="bm-empty">아직 북마크한 브랜드가 없어요. <a href="#industries">업종 인사이트</a>나 <a href="index.html?mode=brief">1분 판도 브리핑</a>, 5라운드 판도 대결 결과에서 <b>내 브랜드 북마크</b>를 누르면 이 자리에 쌓이고, 다음 주에 다시 열면 점수 변화가 표시됩니다.</p>
        </div>
        <p class="scroll-note">이 브라우저에만 저장됩니다(localStorage). 저장한 주의 점수와 지금 점수를 나란히 보여줍니다. 출처: GenRank.com · 측정 주 {esc(week)}.</p>
      </section>

      <!-- E. 주간 점검 스탬프 -->
      <section id="stamp" class="scroll-sec panel-stamp" aria-labelledby="stampTitle">
        <h3 id="stampTitle" class="scroll-h">주간 점검 스탬프 <span>매주 월요일 확인하면 연속 주가 쌓입니다</span></h3>
        <div id="stampBox" class="stamp-box" aria-live="polite">
          <p class="stamp-empty">이번 주({esc(week)}) 점검을 찍으면 연속 확인 주가 1주부터 쌓입니다.</p>
        </div>
        <button class="btn btn-primary" id="btnStamp" type="button" data-act="stamp">이번 주 점검 스탬프 찍기</button>
        <p class="scroll-note">1분 판도 브리핑을 열거나 5라운드 대결·카테고리 선택전을 끝내도 자동으로 찍힙니다. 기록은 이 브라우저(localStorage)에만 남습니다.</p>
      </section>

      <p class="rankings-foot">모든 점수·순위·지난주 순위는 GenRank.com API v2 응답 그대로이며, 격차·점유율·변동·추격 난이도는 그 값에서 자동 계산한 파생 지표입니다. 원본 데이터 출처: <a href="https://www.genrank.com/ko-kr" target="_blank" rel="noopener">GenRank.com</a> · 측정 주 {esc(week)}</p>
    </div>
  </section>
</main>

{footer("", snap)}

<div id="toast" class="toast" role="status" aria-live="polite" hidden></div>
<script id="genrank-static" type="application/json">{snapshot_json}</script>
<script src="assets/js/game.js" defer></script>
<script src="assets/js/planner.js" defer></script>
</body>
</html>
"""
    return page.replace("{ROOT}", "")


# ----------------------------------------------------------------------------
# 카테고리 페이지
# ----------------------------------------------------------------------------
def build_category(snap: dict, ins: dict, c: dict) -> str:
    week = c.get("week_start") or snap.get("week_start", "")
    meth = snap.get("methodology_version", "")
    fdate = (snap.get("fetched_at") or "")[:10]
    key = c["key"]
    name = c["name_ko"]
    url = c["url"]
    top = c["rankings"][0]
    rc = next(x for x in ins["categories"] if x["key"] == key)
    top1r = snap["categories"][[x["key"] for x in snap["categories"]].index(key)]["rankings"][0]
    prev_available = rc["prev_available"]
    chase_by_id = {x["id"]: x for x in rc["chase"]}
    move_by_id = {m["id"]: m for m in rc["moves"]}

    trs = []
    for r in c["rankings"]:
        row_cls = ' class="top1"' if r["rank"] == 1 else ""
        if r["rank"] == 1:
            chase_cell = '<span class="ct-top">선두</span>'
        else:
            ch = chase_by_id.get(r["id"])
            chase_cell = (
                f'<span class="ct-gap">{f2(ch["gap_to_above"])}점 부족</span>'
                f'<span class="ct-sub">1위 대비 {ch["pct_of_leader"]:.1f}%</span>'
            )
        trs.append(
            f'<tr{row_cls}>'
            f'<td class="c-rank">{r["rank"]}</td>'
            f'<td class="c-name"><a href="../../brand/{esc(r["id"])}/index.html">{esc(r["name"])}</a></td>'
            f'<td class="c-score">{f2(r["score"])}</td>'
            f'<td class="c-chase">{chase_cell}</td>'
            f'<td class="c-mv">{previous_cell(r["rank"], r.get("previous_rank"), prev_available)}</td>'
            f'<td class="c-link"><a href="{esc(r["url"])}" target="_blank" rel="noopener">GenRank.com</a></td>'
            f'</tr>'
        )
    table_rows = "\n".join(trs)

    # 이번 주 변동 목록 (실제 previous_rank 차이)
    move_items = []
    for m in rc["moves"]:
        cls = "up" if m["delta"] > 0 else "down"
        arrow = f'▲ {m["delta"]}' if m["delta"] > 0 else f'▼ {-m["delta"]}'
        move_items.append(
            f'<li class="move-row"><span class="mv-big {cls}">{arrow}</span>'
            f'<a class="move-name" href="../../brand/{esc(m["id"])}/index.html">{esc(m["name"])}</a>'
            f'<span class="move-pos">지난주 {m["previous_rank"]}위 → 이번 주 {m["rank"]}위 · {f2(m["score"])}점</span>'
            f'<a class="move-src" href="{esc(m["url"])}" target="_blank" rel="noopener">원문</a></li>'
        )
    if not prev_available:
        moves_block = f'<p class="move-note">{esc(rc["move_note"])}</p>'
    elif not move_items:
        moves_block = f'<p class="move-note">{esc(rc["move_note"])}</p>'
    else:
        cnt = rc["counts"]
        extra_new = f' · 신규 진입 {cnt["new"]}곳' if cnt["new"] else ""
        moves_block = (
            f'<p class="move-note">이번 주 변동 — 상승 {cnt["up"]}곳 · 하락 {cnt["down"]}곳{extra_new} (지난주 순위와 비교)</p>'
            f'<ul class="move-list">{"".join(move_items)}</ul>'
        )

    title = f"{name} AI 추천 순위·판도 — GenRank.com {week} 주 | 온닮이 랭크 대전"
    desc = (
        f"{name} GenRank.com AI 6곳 종합 랭킹 상위 15개. 1위 {top['name']} {f2(top['score'])}점, "
        f"2위 {c['rankings'][1]['name']} {f2(c['rankings'][1]['score'])}점, 격차 {f2(rc['gap12'])}점(1위의 {rc['gap12_pct']:.1f}%) — 판정 '{rc['regime']}'. "
        f"상위 3개 점유율 {rc['top3_share_pct']:.1f}%. 측정 주 {week} · 출처: GenRank.com."
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": f"{name} — GenRank.com AI 6곳 종합 랭킹 ({week} 주)",
        "url": f"{SITE_URL}/cat/{key}/",
        "itemListOrder": "https://schema.org/ItemListOrderDescending",
        "numberOfItems": len(c["rankings"]),
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": r["rank"],
                "name": r["name"],
                "url": f"{SITE_URL}/brand/{r['id']}/",
            }
            for r in c["rankings"]
        ],
    }
    extra = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'

    other_cats = "{other_cats}"
    page = head(title, desc, f"{SITE_URL}/cat/{key}/", extra)
    page += f"""
<body class="page-sub">
{topbar("../../", week)}
<main class="sub-main">
  <nav class="crumbs" aria-label="위치"><a href="../../index.html">온닮이 랭크 대전</a><span aria-hidden="true">›</span><a href="../../index.html#rankings">이번 주 판도</a><span aria-hidden="true">›</span><span>{esc(name)}</span></nav>

  <header class="cat-hero">
    <p class="cat-kicker">GENRANK.COM RANKING · {esc(week)} 주 · 방법론 v{esc(str(meth))}</p>
    <h1>{esc(name)}</h1>
    <p class="cat-lead">AI 6곳 종합 점수 상위 {len(c["rankings"])}개 브랜드 · 이 업종 전체 {int(c.get("total") or 0):,}곳 · 질문 {c.get("questions", "-")}개 · 측정 주 {esc(week)}</p>
    <div class="cat-actions">
      <a class="btn btn-primary" href="../../index.html?mode=brief&amp;cat={esc(key)}">이 업종 1분 판도 브리핑 열기</a>
      <a class="btn" href="../../index.html?cat={esc(key)}&amp;mode=duel">이 업종으로 5문제 도전</a>
      <a class="btn btn-ghost" href="{esc(url)}" target="_blank" rel="noopener">GenRank.com에서 전체 순위 보기</a>
    </div>
  </header>

  <section class="cat-top" aria-label="1위 브랜드">
    <p class="cat-top-kicker">이번 주 1위</p>
    <p class="cat-top-name"><a href="../../brand/{esc(top["id"])}/index.html">{esc(top["name"])}</a></p>
    <p class="cat-top-score"><b>{f2(top["score"])}</b>점 <span>· AI 6곳 종합 · 지난주 {top.get("previous_rank") if prev_available and top.get("previous_rank") else "–"}위</span></p>
    <p class="cat-top-src">출처: GenRank.com · <a href="{esc(top["url"])}" target="_blank" rel="noopener">브랜드 원문 페이지</a> · <a href="{esc(url)}" target="_blank" rel="noopener">업종 원문 페이지</a></p>
  </section>

  <section class="insight-card" aria-labelledby="insightTitle">
    <h2 id="insightTitle" class="sub-h">이 업종 1분 판도 <span>측정 주 {esc(week)} · 실제 응답에서 자동 계산</span></h2>
    <p class="insight-sentence">{regime_badge(rc)} {esc(rc["insight"])}</p>
    <div class="insight-metrics">
      <div class="im"><span class="im-k">1·2위 격차</span><span class="im-v">{f2(rc["gap12"])}<small>점</small></span><span class="im-s">1위 {esc(top["name"])} {f2(top["score"])}점 대비 {rc["gap12_pct"]:.1f}%</span></div>
      <div class="im"><span class="im-k">상위 3개 점유율</span><span class="im-v">{rc["top3_share_pct"]:.1f}<small>%</small></span><span class="im-s">{esc(" · ".join(rc["top3_names"]))} · 상위 15개 점수 합 기준</span></div>
      <div class="im"><span class="im-k">추격 난이도 (2위)</span><span class="im-v">{f2(rc["chase"][0]["gap_to_above"])}<small>점</small></span><span class="im-s">2위 {esc(rc["chase"][0]["name"])}가 1위 대비 {rc["chase"][0]["pct_of_leader"]:.1f}%</span></div>
    </div>
    {gauge_html(rc["gap12_pct"], rc["regime_code"], f"{name} 1·2위 격차율 {rc['gap12_pct']:.1f}%, 판정 {rc['regime']}", big=True)}
    <p class="insight-rule">판정 규칙 — 1·2위 격차율 = (1위−2위)÷1위×100 · 상위 3개 점유율 = 상위 3개 점수 합 ÷ 상위 15개 점수 합 × 100 · 격차율 20% 이상 또는 점유율 50% 이상 = <b>독주</b>, 격차율 5% 미만이면서 점유율 40% 미만 = <b>혼전</b>, 그 밖 = <b>경합</b>. 출처: GenRank.com · 측정 주 {esc(week)}.</p>
    <div class="move-block">
      {moves_block}
    </div>
  </section>

  <section class="cat-table-wrap" aria-labelledby="rankTableTitle">
    <h2 id="rankTableTitle" class="sub-h">상위 {len(c["rankings"])}개 브랜드 랭킹 <span>측정 주 {esc(week)} · 추격 격차와 지난주 순위</span></h2>
    <div class="table-scroll">
    <table class="cat-table">
      <thead><tr><th scope="col">순위</th><th scope="col">브랜드</th><th scope="col">AI 6곳 종합 점수</th><th scope="col">추격 격차</th><th scope="col">지난주</th><th scope="col">출처</th></tr></thead>
      <tbody>
{table_rows}
      </tbody>
    </table>
    </div>
    <p class="table-note">점수는 GenRank.com API v2 응답 원값을 소수 둘째 자리까지 표시한 값입니다. <b>추격 격차</b>는 바로 위 순위와의 점수 차, <b>1위 대비</b>는 해당 점수 ÷ 1위 점수 × 100입니다. 브랜드 이름을 누르면 이 게임 안의 브랜드 페이지로, 출처 링크를 누르면 GenRank.com 원문으로 이동합니다. <strong>출처: GenRank.com · 측정 주 {esc(week)}</strong>{" · 이 업종은 지난주 순위가 없어(이번 주 첫 측정) 지난주 열을 계산할 수 없습니다." if not prev_available else ""}</p>
  </section>

  <section class="cat-cta">
    <h2 class="sub-h">이 업종으로 한 판</h2>
    <p>위 15개 브랜드 중 두 개를 골라, AI 6곳 종합 점수가 더 높은 쪽을 5문제 동안 맞혀 보세요. 하트 3개, 30초면 끝나고 결과 화면에서 이 업종 브랜드를 바로 북마크하고 브리핑 문구를 복사할 수 있습니다.</p>
    <div class="cat-actions">
      <a class="btn btn-primary" href="../../index.html?cat={esc(key)}&amp;mode=duel">카테고리 선택전 도전하기</a>
      <a class="btn" href="../../index.html?mode=battle">5라운드 판도 대결 시작</a>
      <a class="btn btn-ghost" href="../../index.html?mode=brief&amp;cat={esc(key)}">1분 브리핑 문구 복사</a>
    </div>
  </section>

  <nav class="cat-other" aria-label="다른 카테고리">
    <h2 class="sub-h">다른 업종 바로 비교</h2>
    <ul class="cat-other-list">
{other_cats}
    </ul>
  </nav>
</main>
{footer("../../", snap)}
</body>
</html>
"""
    return page.replace("{ROOT}", "../../")


# ----------------------------------------------------------------------------
# 브랜드 페이지
# ----------------------------------------------------------------------------
def build_brand(snap: dict, ins: dict, brand_id: str, entries: list[dict]) -> str:
    """entries: [{cat, r, prev, next}] (한 브랜드가 여러 카테고리에 나오면 모두)"""
    week = snap.get("week_start", "")
    meth = snap.get("methodology_version", "")
    fdate = (snap.get("fetched_at") or "")[:10]
    first = entries[0]
    name = first["r"]["name"]
    rc_by_key = {x["key"]: x for x in ins["categories"]}

    blocks = []
    for e in entries:
        c = e["cat"]
        r = e["r"]
        rc = rc_by_key[c["key"]]
        top = c["rankings"][0]
        chase_by_id = {x["id"]: x for x in rc["chase"]}
        prev_rank = r.get("previous_rank")
        if not rc["prev_available"]:
            prev_txt = "지난주 순위 없음(이번 주 첫 측정)"
            move_html = ""
        elif prev_rank is None:
            prev_txt = "지난주 순위 없음(신규 진입)"
            move_html = '<span class="brand-move new">신규 진입</span>'
        else:
            prev_txt = f"지난주 {prev_rank}위"
            delta = int(prev_rank) - int(r["rank"])
            if delta > 0:
                move_html = f'<span class="brand-move up">▲ {delta} 상승 · 지난주 {prev_rank}위 → 이번 주 {r["rank"]}위</span>'
            elif delta < 0:
                move_html = f'<span class="brand-move down">▼ {-delta} 하락 · 지난주 {prev_rank}위 → 이번 주 {r["rank"]}위</span>'
            else:
                move_html = f'<span class="brand-move same">– 변동 없음 · 지난주와 같은 {r["rank"]}위</span>'
        nav_prev = (
            f'<a href="../{esc(e["prev"]["id"])}/index.html">▲ 윗순위 · {esc(e["prev"]["name"])}</a>'
            if e.get("prev") else '<span>▲ 윗순위 없음 (1위)</span>'
        )
        nav_next = (
            f'<a href="../{esc(e["next"]["id"])}/index.html">▼ 아랫순위 · {esc(e["next"]["name"])}</a>'
            if e.get("next") else '<span>▼ 아랫순위 없음</span>'
        )
        if r["rank"] == 1:
            chase_html = (
                f'<p class="brand-chase"><b>추격 난이도 — 이 업종 1위.</b> 2위 {esc(rc["chase"][0]["name"])}와 {f2(rc["gap12"])}점 차(1위의 {rc["gap12_pct"]:.1f}%)로 앞서 있습니다. '
                f'상위 3개 점유율 {rc["top3_share_pct"]:.1f}% · 판정 {regime_badge(rc)}</p>'
            )
        else:
            ch = chase_by_id.get(r["id"])
            if ch:
                chase_html = (
                    f'<p class="brand-chase"><b>추격 난이도.</b> 바로 위 {esc(ch["above_name"])}까지 <b>{f2(ch["gap_to_above"])}점 부족</b>(이 업종 {r["rank"]-1}위 점수 − 내 점수) · '
                    f'1위 {esc(top["name"])} 대비 <b>{ch["pct_of_leader"]:.1f}%</b> 수준. '
                    f'업종 판정 {regime_badge(rc)} · 상위 3개 점유율 {rc["top3_share_pct"]:.1f}%</p>'
                )
            else:
                chase_html = ""
        blocks.append(
            f"""<section class="brand-block">
  <p class="brand-cat"><a href="../../cat/{esc(c["key"])}/index.html">{esc(c["name_ko"])}</a> · 측정 주 {esc(c.get("week_start") or week)}</p>
  <p class="brand-rankline"><span class="brand-rank">{r["rank"]}위</span><span class="brand-score">{f2(r["score"])}점</span><span class="brand-prev">{esc(prev_txt)}</span>{move_html}</p>
  <div class="brand-bars" aria-hidden="true"><span style="width:{max(6, min(100, r["score"] / top["score"] * 100)):.1f}%"></span></div>
  <p class="brand-note">이 업종 1위 {esc(top["name"])} {f2(top["score"])}점 대비 {r["score"] / top["score"] * 100:.1f}% 수준의 AI 6곳 종합 점수입니다. {esc(rc["insight"])} 출처: GenRank.com · <a href="{esc(r["url"])}" target="_blank" rel="noopener">GenRank.com 브랜드 원문</a> · <a href="{esc(c["url"])}" target="_blank" rel="noopener">업종 원문</a></p>
  {chase_html}
  <nav class="brand-nav" aria-label="같은 카테고리 이웃 순위">{nav_prev}{nav_next}</nav>
  <div class="cat-actions">
    <a class="btn btn-primary" href="../../index.html?mode=brief&amp;cat={esc(c["key"])}">이 업종 1분 판도 브리핑</a>
    <a class="btn" href="../../index.html?cat={esc(c["key"])}&amp;mode=duel">이 업종으로 5문제 도전</a>
    <a class="btn btn-ghost" href="../../index.html?bookmark={esc(r["id"])}&amp;cat={esc(c["key"])}#bookmarks">이 브랜드 북마크하고 홈에서 추적</a>
    <a class="btn btn-ghost" href="../../cat/{esc(c["key"])}/index.html">{esc(c["name_ko"])} 상위 15개 보기</a>
  </div>
</section>"""
        )
    body = "\n".join(blocks)

    title = f"{name} — AI 6곳 추천 순위 {first['r']['rank']}위 ({first['cat']['name_ko']}) | 온닮이 랭크 대전"
    desc = (
        f"{name}: {first['cat']['name_ko']} 부문 GenRank.com AI 6곳 종합 {first['r']['rank']}위, "
        f"{f2(first['r']['score'])}점 (측정 주 {week}). 추격 난이도·이번 주 변동·업종 판정과 함께 확인하세요. 출처: GenRank.com."
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "Thing",
        "name": name,
        "url": f"{SITE_URL}/brand/{brand_id}/",
        "description": desc,
        "sameAs": first["r"]["url"],
    }
    extra = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'

    page = head(title, desc, f"{SITE_URL}/brand/{brand_id}/", extra)
    page += f"""
<body class="page-sub">
{topbar("../../", week)}
<main class="sub-main">
  <nav class="crumbs" aria-label="위치"><a href="../../index.html">온닮이 랭크 대전</a><span aria-hidden="true">›</span><a href="../../index.html#rankings">이번 주 판도</a><span aria-hidden="true">›</span><a href="../../cat/{esc(first["cat"]["key"])}/index.html">{esc(first["cat"]["name_ko"])}</a><span aria-hidden="true">›</span><span>{esc(name)}</span></nav>
  <header class="brand-hero">
    <p class="cat-kicker">GENRANK.COM BRAND · AI 6곳 종합 점수 · 측정 주 {esc(week)} · 방법론 v{esc(str(meth))}</p>
    <h1>{esc(name)}</h1>
    <p class="cat-lead">데이터 기준일 {esc(fdate)} · 출처: GenRank.com</p>
  </header>
{body}
</main>
{footer("../../", snap)}
</body>
</html>
"""
    return page.replace("{ROOT}", "../../")


# ----------------------------------------------------------------------------
def main() -> None:
    snap = load_snapshot()
    ins = INS.compute(snap)
    with open(INS_PATH, "w", encoding="utf-8") as f:
        json.dump(ins, f, ensure_ascii=False, separators=(",", ":"))

    cats = snap["categories"]
    week = snap.get("week_start", "")

    # 루트
    root_html = build_root(snap, ins)
    with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(root_html)

    # 이전 빌드 정리
    for d in ("cat", "brand"):
        p = os.path.join(ROOT, d)
        if os.path.isdir(p):
            shutil.rmtree(p)

    # 카테고리 페이지
    urls = [(SITE_URL + "/", "1.0")]
    for c in cats:
        d = os.path.join(ROOT, "cat", c["key"])
        os.makedirs(d, exist_ok=True)
        others = "\n".join(
            f'<li><a href="../../cat/{esc(o["key"])}/index.html">{esc(o["name_ko"])} <span>{o["rankings"][0]["name"]} 1위</span></a></li>'
            for o in cats if o["key"] != c["key"]
        )
        page = build_category(snap, ins, c).replace("{other_cats}", others)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
            f.write(page)
        urls.append((f"{SITE_URL}/cat/{c['key']}/", "0.8"))

    # 브랜드 페이지 (id 기준 묶음)
    brands: dict[str, list] = {}
    for c in cats:
        rr = c["rankings"]
        for i, r in enumerate(rr):
            brands.setdefault(r["id"], []).append(
                {"cat": c, "r": r, "prev": rr[i - 1] if i > 0 else None, "next": rr[i + 1] if i + 1 < len(rr) else None}
            )
    for bid, entries in brands.items():
        d = os.path.join(ROOT, "brand", bid)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
            f.write(build_brand(snap, ins, bid, entries))
        urls.append((f"{SITE_URL}/brand/{bid}/", "0.5"))

    # sitemap.xml
    lastmod = (snap.get("fetched_at") or "")[:10] or datetime.now().strftime("%Y-%m-%d")
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, prio in urls:
        sm.append(f"  <url><loc>{esc(u)}</loc><lastmod>{lastmod}</lastmod><priority>{prio}</priority></url>")
    sm.append("</urlset>")
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(sm) + "\n")

    # robots.txt
    with open(os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8") as f:
        f.write("User-agent: *\nAllow: /\n\n" f"Sitemap: {SITE_URL}/sitemap.xml\n")

    # 정적 호스팅용 캐시 헤더(_headers) — GitHub Pages는 이 파일을 무시한다
    with open(os.path.join(ROOT, "_headers"), "w", encoding="utf-8") as f:
        f.write(
            "/*\n"
            "  X-Content-Type-Options: nosniff\n"
            "  Referrer-Policy: strict-origin-when-cross-origin\n"
            "  X-Frame-Options: SAMEORIGIN\n"
            "  Permissions-Policy: geolocation=(self), microphone=(), camera=()\n"
            "\n"
            "/data/*\n"
            "  Cache-Control: public, max-age=300\n"
            "\n"
            "/assets/*\n"
            "  Cache-Control: public, max-age=604800\n"
            "\n"
            "/index.html\n"
            "  Cache-Control: public, max-age=0, must-revalidate\n"
        )

    print(f"built: index.html, cat x{len(cats)}, brand x{len(brands)}, sitemap urls={len(urls)}, robots.txt, _headers, data/insights.json")
    print("week_start:", week, "| fetched_at:", snap.get("fetched_at"))
    print("regimes:", ins["overall"]["regime_counts"], "| moves:", ins["overall"]["counts"])


if __name__ == "__main__":
    main()
