#!/usr/bin/env python3
"""data/genrank_snapshot.json -> 정적 HTML / sitemap / robots / _headers 생성.

사용:
    python3 scripts/build_pages.py

생성물:
    index.html                     게임 본체 + JS 없이도 읽히는 정적 랭킹 미리보기
    cat/{key}/index.html           카테고리별 정적 랭킹 페이지 (20개)
    brand/{id}/index.html          브랜드별 정적 페이지 (292개, 중복 브랜드는 카테고리 묶음)
    sitemap.xml · robots.txt · _headers
"""
from __future__ import annotations

import html
import json
import os
import shutil
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAP_PATH = os.path.join(ROOT, "data", "genrank_snapshot.json")
SITE_URL = "https://startupinsight108-pixel.github.io/ondarmi-rank-battle"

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


def previous_cell(rank: int, prev) -> str:
    if prev is None:
        return '<span class="mv mv-new">신규</span>'
    d = int(prev) - int(rank)
    if d > 0:
        return f'<span class="mv mv-up" title="지난주 {prev}위">▲ {d}</span>'
    if d < 0:
        return f'<span class="mv mv-down" title="지난주 {prev}위">▼ {-d}</span>'
    return f'<span class="mv mv-same" title="지난주 {prev}위">–</span>'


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
  <p class="foot-note">GenRank.com 점수는 AI 서비스 6곳(ChatGPT · 네이버 AI 브리핑 · 네이버 AI탭 · Claude · Gemini · 구글 AI 개요)의 답변에 브랜드가 언급된 정도를 정리한 AI 추천 순위입니다. 품질 순위나 판매 순위가 아닙니다.</p>
  <p class="foot-credit">제작 존킴(Johnkim) · 온닮이 랭크 대전 v1.0 · <a href="{root_prefix}index.html">게임 홈</a> · <a href="{root_prefix}index.html#rankings">이번 주 랭킹</a></p>
</footer>"""


# ----------------------------------------------------------------------------
# 루트 index.html
# ----------------------------------------------------------------------------
def build_root(snap: dict) -> str:
    week = snap.get("week_start", "")
    prev = snap.get("previous_week", "")
    meth = snap.get("methodology_version", "")
    fdate = (snap.get("fetched_at") or "")[:10]
    cats = snap["categories"]
    card_count = sum(len(c["rankings"]) for c in cats)
    brand_count = len({r["id"] for c in cats for r in c["rankings"]})

    rows = []
    for c in cats:
        top3 = " · ".join(
            f'<span class="rr-t">{r["rank"]} {esc(r["name"])} <b>{f2(r["score"])}</b></span>'
            for r in c["rankings"][:3]
        )
        rows.append(
            f'<li><a class="rank-row" href="cat/{esc(c["key"])}/index.html">'
            f'<span class="rr-name">{esc(c["name_ko"])}</span>'
            f'<span class="rr-top">{top3}</span>'
            f'<span class="rr-go" aria-hidden="true">›</span></a></li>'
        )
    rank_list = "\n".join(rows)

    snapshot_json = json.dumps(snap, ensure_ascii=False, separators=(",", ":"))
    snapshot_json = snapshot_json.replace("</", "<\\/")

    desc = (
        f"GenRank.com 주간 AI 추천 랭킹을 5라운드 카드 배틀로 바꾼 웹 게임. "
        f"카페·커피·편의점·K-드라마·AI 등 {len(cats)}개 카테고리, 실제 GenRank.com 점수 카드 {card_count}장으로 "
        f"AI 6곳의 선택을 맞혀라. 출처: GenRank.com · 측정 주 {week}."
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "VideoGame",
        "name": "온닮이 랭크 대전",
        "alternateName": "Ondarmi Rank Battle",
        "url": SITE_URL + "/",
        "description": desc,
        "inLanguage": "ko",
        "genre": "카드 배틀 · 퀴즈 게임",
        "gamePlatform": "웹 브라우저",
        "image": SITE_URL + "/assets/og/og-cover.png",
        "author": {"@type": "Person", "name": "존킴(Johnkim)"},
        "isBasedOn": {"@type": "Dataset", "name": "GenRank.com API v2 주간 랭킹", "url": "https://www.genrank.com"},
    }
    extra = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'

    page = head(
        f"온닮이 랭크 대전 — GenRank.com AI 6곳 랭킹 카드 배틀 게임",
        desc,
        SITE_URL + "/",
        extra,
    )
    page += f"""
<body class="page-root">
<a class="skip-link" href="#rankings">이번 주 GenRank 랭킹으로 건너뛰기</a>
{topbar("", week)}

<main id="main">
  <!-- ① 첫 화면 -->
  <section id="screen-title" class="screen title-screen" aria-labelledby="gameTitle">
    <div class="title-hero">
      <div class="title-copy">
        <p class="kicker">GENRANK.COM 공모전 2027 개발 트랙 · AI 6곳의 주간 랭킹 카드 배틀</p>
        <h1 id="gameTitle"><span class="t-main">온닮이</span><span class="t-sub">랭크 대전</span></h1>
        <p class="subtitle">AI 6곳의 왕좌를 걸고 펼쳐지는 5라운드 브랜드 승부</p>
        <p class="lead">GenRank.com이 매주 매기는 브랜드 순위, 그 점수가 곧 카드의 전투력입니다.<br> 5판 동안 라이벌과 카드를 맞대고, 실제 점수 차이로 승부를 가립니다.</p>
        <div class="mode-list" role="group" aria-label="게임 모드 선택">
          <button class="mode-btn mode-primary" id="btnBattle" type="button">
            <span class="mode-kicker">메인 모드</span>
            <span class="mode-name">5라운드 대장전</span>
            <span class="mode-desc">체력 100 · 무작위 5개 카테고리 · 전술과 3장의 카드로 정면 승부</span>
          </button>
          <button class="mode-btn" id="btnDuelPick" type="button">
            <span class="mode-kicker">즉답 모드</span>
            <span class="mode-name">도전! 카테고리 선택전</span>
            <span class="mode-desc">좋아하는 카테고리 하나를 골라 5문제, 더 높은 AI 점수를 맞혀라</span>
          </button>
        </div>
        <p class="title-foot" id="titleFoot">데이터 기준일 {esc(fdate)} · 측정 주 {esc(week)} (방법론 v{esc(str(meth))}) · 브랜드 카드 {card_count}장 · <a href="#rankings">이번 주 랭킹 20개 카테고리 보기</a></p>
      </div>
      <div class="title-art" aria-hidden="true">
        <figure class="art-rival"><img src="assets/chars/h006.webp" alt="" width="480" height="623" decoding="async"></figure>
        <figure class="art-hero"><img src="assets/chars/h001.webp" alt="" width="480" height="623" decoding="async"></figure>
        <span class="art-ring"></span>
        <span class="art-seal">對戰</span>
      </div>
    </div>
  </section>

  <!-- ② 5라운드 대장전 -->
  <section id="screen-battle" class="screen battle-screen" hidden aria-label="5라운드 대장전">
    <div class="battle-hud" id="battleHud"></div>
    <div class="battle-stage" id="battleStage"></div>
    <div class="reveal-panel" id="battleReveal" hidden></div>
  </section>

  <!-- ③ 결과 -->
  <section id="screen-result" class="screen result-screen" hidden aria-label="대전 결과"></section>

  <!-- ④ 카테고리 선택 -->
  <section id="screen-duelpick" class="screen duelpick-screen" hidden aria-label="카테고리 선택"></section>

  <!-- ⑤ 카테고리 선택전 -->
  <section id="screen-duel" class="screen duel-screen" hidden aria-label="카테고리 선택전"></section>

  <!-- 로딩 오류 -->
  <section id="screen-error" class="screen error-screen" hidden aria-label="데이터 오류"></section>

  <!-- 정적 SEO: JS 없이도 읽히는 이번 주 랭킹 -->
  <section id="rankings" class="rankings" aria-labelledby="rankingsTitle">
    <div class="rankings-inner">
      <header class="rankings-head">
        <p class="rankings-kicker">GENRANK.COM WEEKLY RANKINGS · {esc(week)} 주</p>
        <h2 id="rankingsTitle">이번 주 GenRank.com 랭킹 <span>20개 카테고리 · 상위 3개</span></h2>
        <p class="rankings-desc">AI 서비스 6곳(ChatGPT · 네이버 AI 브리핑 · 네이버 AI탭 · Claude · Gemini · 구글 AI 개요)에 매주 같은 질문을 하고 답변에 나온 브랜드를 세어 매긴 순위입니다. 카테고리를 누르면 상위 15개 브랜드의 실제 점수와 GenRank.com 원문 링크를 볼 수 있습니다.</p>
        <p class="rankings-meta">측정 주 {esc(week)} (이전 주 {esc(prev)}) · 방법론 v{esc(str(meth))} · 데이터 기준일 {esc(fdate)} · 수록 브랜드 {brand_count}곳 · 카드 {card_count}장</p>
      </header>
      <ol class="rank-list">
{rank_list}
      </ol>
      <p class="rankings-foot">모든 점수·순위는 GenRank.com API v2 응답 그대로입니다. 원본 데이터 출처: <a href="https://www.genrank.com/ko-kr" target="_blank" rel="noopener">GenRank.com</a></p>
    </div>
  </section>
</main>

{footer("", snap)}

<script id="genrank-static" type="application/json">{snapshot_json}</script>
<script src="assets/js/game.js" defer></script>
</body>
</html>
"""
    return page.replace("{ROOT}", "")


# ----------------------------------------------------------------------------
# 카테고리 페이지
# ----------------------------------------------------------------------------
def build_category(snap: dict, c: dict) -> str:
    week = c.get("week_start") or snap.get("week_start", "")
    meth = snap.get("methodology_version", "")
    fdate = (snap.get("fetched_at") or "")[:10]
    key = c["key"]
    name = c["name_ko"]
    url = c["url"]
    top = c["rankings"][0]

    trs = []
    for r in c["rankings"]:
        row_cls = ' class="top1"' if r["rank"] == 1 else ""
        trs.append(
            f'<tr{row_cls}>'
            f'<td class="c-rank">{r["rank"]}</td>'
            f'<td class="c-name"><a href="../../brand/{esc(r["id"])}/index.html">{esc(r["name"])}</a></td>'
            f'<td class="c-score">{f2(r["score"])}</td>'
            f'<td class="c-mv">{previous_cell(r["rank"], r.get("previous_rank"))}</td>'
            f'<td class="c-link"><a href="{esc(r["url"])}" target="_blank" rel="noopener">GenRank.com</a></td>'
            f'</tr>'
        )
    table_rows = "\n".join(trs)

    title = f"{name} AI 추천 순위 — GenRank.com {week} 주 | 온닮이 랭크 대전"
    desc = (
        f"{name} 부문 GenRank.com AI 6곳 종합 랭킹 상위 15개. 1위 {top['name']} {f2(top['score'])}점, "
        f"2위 {c['rankings'][1]['name']} {f2(c['rankings'][1]['score'])}점. 측정 주 {week} · 출처: GenRank.com. "
        f"이 카테고리로 5문제 맞히기 게임에 바로 도전해 보세요."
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
  <nav class="crumbs" aria-label="위치"><a href="../../index.html">온닮이 랭크 대전</a><span aria-hidden="true">›</span><a href="../../index.html#rankings">이번 주 랭킹</a><span aria-hidden="true">›</span><span>{esc(name)}</span></nav>

  <header class="cat-hero">
    <p class="cat-kicker">GENRANK.COM RANKING · {esc(week)} 주 · 방법론 v{esc(str(meth))}</p>
    <h1>{esc(name)}</h1>
    <p class="cat-lead">AI 6곳 종합 점수 상위 {len(c["rankings"])}개 브랜드 · 이 카테고리 전체 {int(c.get("total") or 0):,}곳 · 질문 {c.get("questions", "-")}개</p>
    <div class="cat-actions">
      <a class="btn btn-primary" href="../../index.html?cat={esc(key)}&amp;mode=duel">이 카테고리로 도전 — 5문제 맞히기</a>
      <a class="btn btn-ghost" href="{esc(url)}" target="_blank" rel="noopener">GenRank.com에서 전체 순위 보기</a>
    </div>
  </header>

  <section class="cat-top" aria-label="1위 브랜드">
    <p class="cat-top-kicker">이번 주 1위</p>
    <p class="cat-top-name"><a href="../../brand/{esc(top["id"])}/index.html">{esc(top["name"])}</a></p>
    <p class="cat-top-score"><b>{f2(top["score"])}</b>점 <span>· AI 6곳 종합 · 지난주 {top.get("previous_rank") or "–"}위</span></p>
    <p class="cat-top-src">출처: GenRank.com · <a href="{esc(top["url"])}" target="_blank" rel="noopener">브랜드 원문 페이지</a> · <a href="{esc(url)}" target="_blank" rel="noopener">카테고리 원문 페이지</a></p>
  </section>

  <section class="cat-table-wrap" aria-labelledby="rankTableTitle">
    <h2 id="rankTableTitle" class="sub-h">상위 {len(c["rankings"])}개 브랜드 랭킹 <span>측정 주 {esc(week)}</span></h2>
    <div class="table-scroll">
    <table class="cat-table">
      <thead><tr><th scope="col">순위</th><th scope="col">브랜드</th><th scope="col">AI 6곳 종합 점수</th><th scope="col">지난주</th><th scope="col">출처</th></tr></thead>
      <tbody>
{table_rows}
      </tbody>
    </table>
    </div>
    <p class="table-note">점수는 GenRank.com API v2 응답 원값을 소수 둘째 자리까지 표시한 값입니다. 브랜드 이름을 누르면 이 게임 안의 브랜드 페이지로, 출처 링크를 누르면 GenRank.com 원문으로 이동합니다. <strong>출처: GenRank.com · 측정 주 {esc(week)}</strong></p>
  </section>

  <section class="cat-cta">
    <h2 class="sub-h">이 카테고리로 한 판</h2>
    <p>위 15개 브랜드 중 두 개를 골라, AI 6곳 종합 점수가 더 높은 쪽을 5문제 동안 맞혀 보세요. 하트 3개, 30초면 끝납니다.</p>
    <div class="cat-actions">
      <a class="btn btn-primary" href="../../index.html?cat={esc(key)}&amp;mode=duel">카테고리 선택전 도전하기</a>
      <a class="btn btn-ghost" href="../../index.html">5라운드 대장전 시작</a>
    </div>
  </section>

  <nav class="cat-other" aria-label="다른 카테고리">
    <h2 class="sub-h">다른 카테고리</h2>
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
def build_brand(snap: dict, brand_id: str, entries: list[dict]) -> str:
    """entries: [{cat, r, prev, next}] (한 브랜드가 여러 카테고리에 나오면 모두)"""
    week = snap.get("week_start", "")
    meth = snap.get("methodology_version", "")
    fdate = (snap.get("fetched_at") or "")[:10]
    first = entries[0]
    name = first["r"]["name"]
    top = first["cat"]["rankings"][0]

    blocks = []
    for e in entries:
        c = e["cat"]
        r = e["r"]
        prev_rank = r.get("previous_rank")
        prev_txt = f"지난주 {prev_rank}위" if prev_rank else "지난주 순위 없음"
        nav_prev = (
            f'<a href="../{esc(e["prev"]["id"])}/index.html">▲ 윗순위 · {esc(e["prev"]["name"])}</a>'
            if e.get("prev") else '<span>▲ 윗순위 없음 (1위)</span>'
        )
        nav_next = (
            f'<a href="../{esc(e["next"]["id"])}/index.html">▼ 아랫순위 · {esc(e["next"]["name"])}</a>'
            if e.get("next") else '<span>▼ 아랫순위 없음</span>'
        )
        blocks.append(
            f"""<section class="brand-block">
  <p class="brand-cat"><a href="../../cat/{esc(c["key"])}/index.html">{esc(c["name_ko"])}</a> · 측정 주 {esc(c.get("week_start") or week)}</p>
  <p class="brand-rankline"><span class="brand-rank">{r["rank"]}위</span><span class="brand-score">{f2(r["score"])}점</span><span class="brand-prev">{esc(prev_txt)}</span></p>
  <div class="brand-bars" aria-hidden="true"><span style="width:{max(6, min(100, r["score"] / top["score"] * 100)):.1f}%"></span></div>
  <p class="brand-note">이 카테고리 1위 {esc(top["name"])} {f2(top["score"])}점 대비 {r["score"] / top["score"] * 100:.1f}% 수준의 AI 6곳 종합 점수입니다. 출처: GenRank.com · <a href="{esc(r["url"])}" target="_blank" rel="noopener">GenRank.com 브랜드 원문</a> · <a href="{esc(c["url"])}" target="_blank" rel="noopener">카테고리 원문</a></p>
  <nav class="brand-nav" aria-label="같은 카테고리 이웃 순위">{nav_prev}{nav_next}</nav>
  <div class="cat-actions">
    <a class="btn btn-primary" href="../../index.html?cat={esc(c["key"])}&amp;mode=duel">이 카테고리로 5문제 도전</a>
    <a class="btn btn-ghost" href="../../cat/{esc(c["key"])}/index.html">{esc(c["name_ko"])} 상위 15개 보기</a>
  </div>
</section>"""
        )
    body = "\n".join(blocks)

    title = f"{name} — AI 6곳 추천 순위 {first['r']['rank']}위 ({first['cat']['name_ko']}) | 온닮이 랭크 대전"
    desc = (
        f"{name}: {first['cat']['name_ko']} 부문 GenRank.com AI 6곳 종합 {first['r']['rank']}위, "
        f"{f2(first['r']['score'])}점 (측정 주 {week}). 카드 배틀 게임에서 이 브랜드의 실제 점수를 확인하세요. 출처: GenRank.com."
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
  <nav class="crumbs" aria-label="위치"><a href="../../index.html">온닮이 랭크 대전</a><span aria-hidden="true">›</span><a href="../../index.html#rankings">이번 주 랭킹</a><span aria-hidden="true">›</span><a href="../../cat/{esc(first["cat"]["key"])}/index.html">{esc(first["cat"]["name_ko"])}</a><span aria-hidden="true">›</span><span>{esc(name)}</span></nav>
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
    cats = snap["categories"]
    week = snap.get("week_start", "")

    # 루트
    root_html = build_root(snap)
    with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(root_html)

    # 이전 빌드 정리
    for d in ("cat", "brand"):
        p = os.path.join(ROOT, d)
        if os.path.isdir(p):
            shutil.rmtree(p)

    # 카테고리 페이지
    other_template = None
    urls = [(SITE_URL + "/", "1.0")]
    for c in cats:
        d = os.path.join(ROOT, "cat", c["key"])
        os.makedirs(d, exist_ok=True)
        # 다른 카테고리 목록 (자기 제외)
        others = "\n".join(
            f'<li><a href="../../cat/{esc(o["key"])}/index.html">{esc(o["name_ko"])} <span>{o["rankings"][0]["name"]} 1위</span></a></li>'
            for o in cats if o["key"] != c["key"]
        )
        page = build_category(snap, c).replace("{other_cats}", others)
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
            f.write(build_brand(snap, bid, entries))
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
        f.write(
            "User-agent: *\nAllow: /\n\n"
            f"Sitemap: {SITE_URL}/sitemap.xml\n"
        )

    # Cloudflare Pages _headers
    with open(os.path.join(ROOT, "_headers"), "w", encoding="utf-8") as f:
        f.write(
            "/*\n"
            "  X-Content-Type-Options: nosniff\n"
            "  Referrer-Policy: strict-origin-when-cross-origin\n"
            "  X-Frame-Options: SAMEORIGIN\n"
            "  Permissions-Policy: geolocation=(), microphone=(), camera=()\n"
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

    print(f"built: index.html, cat x{len(cats)}, brand x{len(brands)}, sitemap urls={len(urls)}, robots.txt, _headers")
    print("week_start:", week, "| fetched_at:", snap.get("fetched_at"))


if __name__ == "__main__":
    main()
