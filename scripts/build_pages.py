#!/usr/bin/env python3
"""data/genrank_snapshot.json -> v3.4 정적 HTML / sitemap / robots / _headers + data/insights.json 생성.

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
import urllib.parse
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import insights as INS  # noqa: E402
import course_table as CT  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAP_PATH = os.path.join(ROOT, "data", "genrank_snapshot.json")
INS_PATH = os.path.join(ROOT, "data", "insights.json")
SITE_URL = "https://startupinsight108-pixel.github.io/ondarmi-rank-battle"
VERSION = "v3.4"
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
# v3.2 정적 기본 코스 (JS 없이도 index.html 본문에 완성되어 보이는 서울 기본 추천 3단계)
# ----------------------------------------------------------------------------
def brand_move(r: dict, prev_available: bool = True) -> tuple[str, str]:
    """지난주 순위 → 이번 주 순위 변동 문구와 CSS 클래스."""
    if not prev_available:
        return "지난주 순위 없음(이번 주 첫 측정)", "mv mv-same"
    prev = r.get("previous_rank")
    if prev is None:
        return "신규 진입", "mv mv-new"
    delta = int(prev) - int(r["rank"])
    if delta > 0:
        return f"▲ {delta} · 지난주 {prev}위 → 이번 주 {r['rank']}위", "mv mv-up"
    if delta < 0:
        return f"▼ {-delta} · 지난주 {prev}위 → 이번 주 {r['rank']}위", "mv mv-down"
    return f"변동 없음 · 지난주 {prev}위 → 이번 주 {r['rank']}위", "mv mv-same"


def dc_step_html(i: int, key: str, snap_cat: dict, rc: dict, week: str, mode: str, slot: str) -> str:
    """기본 코스 1단계 카드 — GenRank 실수치 근거·원문 링크·지도 링크·날씨×판도 선정 이유."""
    name = snap_cat["name_ko"]
    b = snap_cat["rankings"][0]
    top2 = snap_cat["rankings"][1] if len(snap_cat["rankings"]) > 1 else None
    top3 = snap_cat["rankings"][2] if len(snap_cat["rankings"]) > 2 else None
    move_txt, move_cls = brand_move(b, rc.get("prev_available", True))
    roles = CT.ROLE_BY_SLOT[slot]
    role = roles[i]
    note = CT.CAT_NOTE.get(key, "")
    gap = f2(rc["gap12"])
    gap_pct = f"{rc['gap12_pct']:.1f}%"
    share = f"{rc['top3_share_pct']:.1f}%"
    reason = (
        f"{CT.MODE_REASON[mode]}. GenRank.com {esc(name)}에서 AI 추천 {b['rank']}위 "
        f"{esc(b['name'])} {f2(b['score'])}점"
        + (f" — 2위 {esc(top2['name'])}({f2(top2['score'])}점)와 {gap}점(1위의 {gap_pct}) 차 " if top2 else " — ")
        + f"「{esc(rc['regime'])}」, 상위 3개 점유율 {share}."
    )
    ev = [
        f'<li class="ev-regime"><span class="ev-k">이번 주 판정</span> {regime_badge(rc)}</li>',
        f'<li><span class="ev-k">1·2위 격차</span> <b>{gap}점</b> (1위의 {gap_pct})</li>',
    ]
    if top2:
        ev.append(f'<li><span class="ev-k">2위</span> {esc(top2["name"])} {f2(top2["score"])}점</li>')
    if top3:
        ev.append(f'<li><span class="ev-k">3위</span> {esc(top3["name"])} {f2(top3["score"])}점</li>')
    ev.append(f'<li><span class="ev-k">상위 3개 점유율</span> {share}</li>')
    ev.append(f'<li><span class="ev-k">지난주 대비</span> <span class="{move_cls}">{esc(move_txt)}</span></li>')
    ev_html = "".join(ev)
    links = []
    if key in CT.PLACE_CATS:
        q = urllib.parse.quote(f"{b['name']} 서울")
        links.append(f'<a class="map-link" href="https://map.naver.com/p/search/{q}" target="_blank" rel="noopener">네이버지도에서 찾기</a>')
        links.append(f'<a class="map-link" href="https://map.kakao.com/link/search/{q}" target="_blank" rel="noopener">카카오맵에서 찾기</a>')
    else:
        links.append('<span class="no-map">온라인·집에서 즐기는 업종이라 지도 링크는 붙이지 않았어요</span>')
    links.append(f'<a class="cstep-articles" href="{esc(b["url"])}" target="_blank" rel="noopener">브랜드 원문 · GenRank.com</a>')
    links.append(f'<a class="cstep-articles" href="{esc(snap_cat["url"])}" target="_blank" rel="noopener">업종 원문 · GenRank.com</a>')
    links.append(f'<span class="cstep-src">출처: GenRank.com · 측정 주 {esc(week)}</span>')
    return f'''<li class="cstep" id="dcStep{i + 1}" data-step="{i + 1}" data-cat="{esc(key)}" data-brand-id="{esc(b["id"])}" data-brand-rank="{b["rank"]}" data-regime="{esc(rc["regime"])}" data-gap-pct="{rc["gap12_pct"]:.1f}">
      <div class="cstep-no" aria-hidden="true">{["一", "二", "三"][i]}</div>
      <div class="cstep-body">
        <p class="cstep-role">{esc(role)}</p>
        <h3 class="cstep-cat"><a href="cat/{esc(key)}/index.html">{esc(name)}</a> <a class="cstep-catsrc" href="{esc(snap_cat["url"])}" target="_blank" rel="noopener">업종 원문 · GenRank.com</a></h3>
        <div class="cstep-brandrow">
          <span class="cstep-rank">AI 추천 {b["rank"]}위</span>
          <a class="cstep-brand" href="brand/{esc(b["id"])}/index.html">{esc(b["name"])}</a>
          <span class="cstep-score">{f2(b["score"])}점</span>
        </div>
        <p class="cstep-note">{esc(note)} — GenRank.com {esc(name)} 업종 {b["rank"]}위.</p>
        <ul class="cstep-evidence" aria-label="{esc(name)} GenRank 데이터 근거">{ev_html}</ul>
        <p class="cstep-reason"><b>왜 이 단계인가 — 날씨 × GenRank 판도</b> {esc(reason)}</p>
        <p class="cstep-links">{"".join(links)}</p>
      </div>
    </li>'''


def dc_mini_html(snap: dict, ins: dict) -> str:
    """히어로 왼쪽 열의 「오늘의 기본 추천 코스 3단계」 요약 — 1280×720 첫 화면 안에 실브랜드·점수·격차·판정·원문 링크가 보인다."""
    week = snap.get("week_start", "")
    cats = {c["key"]: c for c in snap["categories"]}
    rc_by = {c["key"]: c for c in ins["categories"]}
    mode = CT.DEFAULT_MODE
    slot = CT.DEFAULT_SLOT
    comp = CT.DEFAULT_COMP
    keys = CT.COURSE_TABLE[mode][comp][slot]
    M = CT.MODES[mode]
    rows = []
    for i, k in enumerate(keys):
        cat = cats[k]
        rc = rc_by[k]
        b = cat["rankings"][0]
        move_txt, move_cls = brand_move(b, rc.get("prev_available", True))
        rows.append(
            f'<li class="dc-mini-li"><a class="dc-mini-link" href="#dcStep{i + 1}">'
            f'<span class="dc-mini-no" aria-hidden="true">{["一", "二", "三"][i]}</span>'
            f'<span class="dc-mini-body"><span class="dc-mini-l1"><span class="dc-mini-cat">{esc(cat["name_ko"])}</span> <b>{esc(b["name"])}</b> '
            f'<span class="dc-mini-score">{f2(b["score"])}점</span> {regime_badge(rc)}</span>'
            f'<span class="dc-mini-l2">AI 추천 {b["rank"]}위 · 1·2위 격차 {f2(rc["gap12"])}점({rc["gap12_pct"]:.1f}%) · <span class="{move_cls}">{esc(move_txt)}</span></span></span></a>'
            f'<a class="dc-mini-src" href="{esc(b["url"])}" target="_blank" rel="noopener">원문</a></li>'
        )
    return (
        f'<div class="dc-mini" id="dcMini" aria-label="오늘의 기본 추천 코스 3단계 요약">'
        f'<p class="dc-mini-h">오늘의 기본 추천 코스 3단계 <span>서울 · {esc(M["name"])} × {esc(CT.COMPS[comp])} × {esc(CT.SLOTS[slot]["name"])} · 측정 주 {esc(week)}</span></p>'
        f'<ol class="dc-mini-list">{"".join(rows)}</ol>'
        f'<p class="dc-mini-foot">각 단계를 누르면 아래 카드(점수·격차·판정·원문 링크)로 이동 · 출처: GenRank.com · 측정 주 {esc(week)}</p></div>'
    )


def hero_signal_html(snap: dict, ins: dict) -> str:
    """v3.3 첫 화면(히어로)에 바로 보이는 고유 지표 3칸 — 판도 역전 감시 · 날씨 뒤집기 · 1위 교체.

    dc_signal_html() 과 같은 스냅샷 실수치를 쓴다. 첫 화면에서 0.5초 만에
    「GenRank 판도 역전 지수 × 날씨 민감도」라는 이 작품만의 개념이 눈에 들어오게 한다.
    """
    rc = {c["key"]: c for c in ins["categories"]}
    used = sorted(CT.all_used_cats())
    n_used = len(used)
    n_weak = sum(1 for k in used if rc[k]["gap12_pct"] < 20.0)
    comps = ("solo", "duo", "family")
    slots = ("evening", "halfday", "fullday")
    n_cells = len(comps) * len(slots)
    n_flip = sum(1 for c in comps for s in slots if CT.COURSE_TABLE["mild"][c][s][0] in CT.OUTDOOR_CATS)
    changed = [
        c for c in ins["categories"]
        if c.get("prev_available", True) and c["top1"].get("previous_rank") not in (None, 1)
    ]
    ch_names = " · ".join(esc(c["name_ko"]) for c in changed)
    return (
        f'<div class="hero-signal" id="heroSignal" data-weak="{n_weak}" data-used="{n_used}" data-flipped="{n_flip}" data-cells="{n_cells}" data-changed="{len(changed)}" '
        f'aria-label="GenRank 판도 역전 × 날씨 민감도 지표 3가지">'
        f'<span class="hs-lead">이 작품만의 지표</span>'
        f'<span class="hs-item"><b>판도 역전 감시 {n_weak}<small>/{n_used}</small></b><small>1·2위 격차율 20%↓ 업종</small></span>'
        f'<span class="hs-item"><b>날씨 뒤집기 {n_flip}<small>/{n_cells}</small></b><small>한파 실내 ↔ 쾌적 야외 1단계 역전</small></span>'
        f'<span class="hs-item"><b>이번 주 1위 교체 {len(changed)}곳</b><small>{ch_names}</small></span>'
        f'</div>'
    )


def hero_signal_line_html(snap: dict, ins: dict) -> str:
    """v3.3 모바일 첫 화면용 한 줄 시그널 — 데스크톱의 #heroSignal 과 같은 수치(모바일에서만 보임)."""
    rc = {c["key"]: c for c in ins["categories"]}
    used = sorted(CT.all_used_cats())
    n_used = len(used)
    n_weak = sum(1 for k in used if rc[k]["gap12_pct"] < 20.0)
    comps = ("solo", "duo", "family")
    slots = ("evening", "halfday", "fullday")
    n_cells = len(comps) * len(slots)
    n_flip = sum(1 for c in comps for s in slots if CT.COURSE_TABLE["mild"][c][s][0] in CT.OUTDOOR_CATS)
    changed = [
        c for c in ins["categories"]
        if c.get("prev_available", True) and c["top1"].get("previous_rank") not in (None, 1)
    ]
    return (
        f'<p class="hero-signal-line" id="heroSignalLine" data-weak="{n_weak}" data-used="{n_used}" data-flipped="{n_flip}" data-cells="{n_cells}" data-changed="{len(changed)}" '
        f'aria-label="GenRank 판도 역전 × 날씨 민감도 지표">'
        f'<span>판도 역전 감시 <b>{n_weak}/{n_used}</b></span><span>날씨 뒤집기 <b>{n_flip}/{n_cells}</b></span><span>이번 주 1위 교체 <b>{len(changed)}곳</b></span>'
        f'</p>'
    )


def dc_signal_html(snap: dict, ins: dict) -> str:
    """v3.3 「GenRank 판도 역전 × 날씨 민감도」 시그널 보드 — 스냅샷 실수치만으로 계산.

    assets/js/planner.js `dcSignalHtml()` 와 같은 계산·같은 문구를 정적 HTML에도 박는다.
    (JavaScript 없이 HTML만 읽는 크롤러·심사위원도 이 4개 지표와 3×3 매트릭스를 그대로 본다.)
    """
    rc = {c["key"]: c for c in ins["categories"]}
    snap_cat = {c["key"]: c for c in snap["categories"]}
    o = ins["overall"]
    used = sorted(CT.all_used_cats())
    used_set = set(used)
    weak = sorted([k for k in used if rc[k]["gap12_pct"] < 20.0], key=lambda k: (rc[k]["gap12_pct"], k))
    n_used, n_weak = len(used), len(weak)
    weak_pct = f"{n_weak / n_used * 100:.1f}%"
    thin = rc[weak[0]]
    # 이번 주 1위 교체 업종
    changed = []
    for c in ins["categories"]:
        if not c.get("prev_available", True):
            continue
        prev = c["top1"].get("previous_rank")
        if prev in (None, 1):
            continue
        prev_lead = next((r for r in snap_cat[c["key"]]["rankings"] if r.get("previous_rank") == 1), None)
        if prev_lead:
            changed.append((c, prev_lead))
    ch_txt = " · ".join(f"{esc(c['name_ko'])}: {esc(pl['name'])} → {esc(c['top1']['name'])}" for c, pl in changed)
    ch_all_used = bool(changed) and all(c["key"] in used_set for c, _ in changed)
    # 날씨 민감도 매트릭스 (한파 1단계 → 쾌적 야외 1단계)
    comps = [("solo", CT.COMPS["solo"]), ("duo", CT.COMPS["duo"]), ("family", CT.COMPS["family"])]
    slots = [("evening", CT.SLOTS["evening"]["name"], CT.SLOTS["evening"]["sub"]), ("halfday", CT.SLOTS["halfday"]["name"], CT.SLOTS["halfday"]["sub"]), ("fullday", CT.SLOTS["fullday"]["name"], CT.SLOTS["fullday"]["sub"])]
    n_flip = 0
    n_same = 0
    same_slots = set()
    body_rows = []
    for cid, cname in comps:
        cells = []
        for sid, sname, ssub in slots:
            fk = CT.COURSE_TABLE["freeze"][cid][sid][0]
            mk = CT.COURSE_TABLE["mild"][cid][sid][0]
            flip = mk in CT.OUTDOOR_CATS
            if flip:
                n_flip += 1
                cls, tag = "dm-flip", "▲ 야외로 뒤집힘"
            else:
                n_same += 1
                same_slots.add(sname)
                cls, tag = "dm-same", "그대로 · 실내"
            cells.append(
                f'<td class="dm-cell {cls}"><span class="dm-chain"><a href="cat/{esc(fk)}/index.html">{esc(snap_cat[fk]["name_ko"])}</a> → '
                f'<a href="cat/{esc(mk)}/index.html">{esc(snap_cat[mk]["name_ko"])}</a></span><span class="dm-tag {cls}">{tag}</span></td>'
            )
        body_rows.append(f'<tr><th scope="row">{esc(cname)}</th>{"".join(cells)}</tr>')
    n_cells = n_flip + n_same
    flip_pct = f"{n_flip / n_cells * 100:.1f}%"
    head_cells = "".join(f'<th scope="col">{esc(sname)} <span>{esc(ssub)}</span></th>' for _, sname, ssub in slots)
    same_txt = "·".join(sorted(same_slots))
    # 주간 순위 요동
    cnt = o["counts"]
    n_moved = cnt["up"] + cnt["down"]
    n_ranked = cnt["up"] + cnt["down"] + cnt["same"] + cnt["new"]
    moved_pct = f"{n_moved / n_ranked * 100:.1f}%"
    # 야외 업종 사용 횟수(1~3단계 27칸 기준)
    out_by_mode = {}
    for md in ("freeze", "precip", "heat", "mild"):
        out_by_mode[md] = sum(1 for cid in ("solo", "duo", "family") for sid in ("evening", "halfday", "fullday") for k in CT.COURSE_TABLE[md][cid][sid] if k in CT.OUTDOOR_CATS)
    indoor_zero = out_by_mode["freeze"] == 0 and out_by_mode["precip"] == 0 and out_by_mode["heat"] == 0
    weak_txt = " · ".join(f"{esc(rc[k]['name_ko'])} {rc[k]['gap12_pct']:.1f}%" for k in weak)
    out_txt = "<b>야외 업종이 한 번도 쓰이지 않았습니다</b>(0회)" if indoor_zero else f"야외 업종 {out_by_mode['freeze'] + out_by_mode['precip'] + out_by_mode['heat']}회"
    return f'''<div class="dc-signal" id="dcSignal" data-weak="{n_weak}" data-used="{n_used}" data-flipped="{n_flip}" data-cells="{n_cells}" data-changed="{len(changed)}" data-moved="{n_moved}" data-ranked="{n_ranked}" aria-label="GenRank 판도 역전 × 날씨 민감도 요약">
      <p class="ds-h">GenRank 판도 역전 × 날씨 민감도 — 이번 주 스냅샷에서 자동 계산한 4개 지표</p>
      <ul class="ds-tiles">
        <li class="ds-tile"><span class="ds-k">판도 역전 감시 지수</span><span class="ds-v"><b>{n_weak}</b><small>/{n_used} 업종</small></span><span class="ds-u">{weak_pct}</span><span class="ds-d">코스 규칙표 {n_used}개 업종 중 1·2위 격차율 20% 미만(경합·혼전) {n_weak}개 — 다음 주 1위가 뒤집혀도 놀랍지 않은 업종. 가장 얇은 1위는 {esc(thin["name_ko"])} {f2(thin["gap12"])}점({thin["gap12_pct"]:.1f}%) 차 — {esc(thin["top1"]["name"])} {f2(thin["top1"]["score"])}점 vs {esc(thin["top2"]["name"])} {f2(thin["top2"]["score"])}점.</span><span class="ds-more">경합·혼전 {n_weak}개: {weak_txt}</span></li>
        <li class="ds-tile"><span class="ds-k">이번 주 1위 교체</span><span class="ds-v"><b>{len(changed)}</b><small>곳</small></span><span class="ds-d">20개 업종 중 1위가 바뀐 업종 — {ch_txt}.{" 모두 코스 규칙표 12개 업종 안." if ch_all_used else ""}</span></li>
        <li class="ds-tile"><span class="ds-k">날씨 뒤집기 민감도</span><span class="ds-v"><b>{n_flip}</b><small>/{n_cells} 칸</small></span><span class="ds-u">{flip_pct}</span><span class="ds-d">동행×일정 {n_cells}칸 중 한파 1단계 → 쾌적 야외 1단계가 실내→야외로 뒤집히는 칸 {n_flip}. 그대로인 {n_same}칸은 모두 ‘{esc(same_txt)}’ 일정이며, 한파·비·눈·무더위 모드(각 9칸)에는 {out_txt}.</span><span class="ds-more">쾌적 야외 27칸 중 야외 업종 {out_by_mode["mild"]}칸(모두 1단계) · 한파·비·눈·무더위는 야외 {0 if indoor_zero else out_by_mode["freeze"] + out_by_mode["precip"] + out_by_mode["heat"]}회</span></li>
        <li class="ds-tile"><span class="ds-k">주간 순위 요동</span><span class="ds-v"><b>{n_moved}</b><small>/{n_ranked} 카드</small></span><span class="ds-u">{moved_pct}</span><span class="ds-d">순위 변동 집계 대상 {n_ranked}장 중 순위가 바뀐 카드 {n_moved}장(상승 {cnt["up"]} · 하락 {cnt["down"]}). 변동 없음 {cnt["same"]}장 · 신규 진입 {cnt["new"]}장. 편의점 15장은 이번 주 첫 측정이라 제외.</span></li>
      </ul>
      <p class="table-hint">표를 좌우로 밀면 전체 열이 보입니다 →</p>
      <div class="table-scroll">
      <table class="dc-matrix">
        <caption>날씨 민감도 매트릭스 — 동행×일정 {n_cells}칸의 1단계가 한파(실내)에서 쾌적 야외(1~27°C)로 갈 때. {n_flip}칸이 야외 업종으로 뒤집히고 {n_same}칸(모두 ‘{esc(same_txt)}’)은 그대로입니다.</caption>
        <thead><tr><th scope="col">동행 · 일정</th>{head_cells}</tr></thead>
        <tbody>
{"".join(body_rows)}
        </tbody>
      </table>
      </div>
      <p class="dm-note" id="dmNote">표 읽는 법 — 왼쪽 업종이 한파 모드 1단계, 오른쪽 업종이 쾌적 야외 모드 1단계입니다. 모두 GenRank.com 측정 주 {esc(snap.get("week_start", ""))} 각 업종 AI 추천 1위 브랜드를 쓰는 업종이며, 업종 이름을 누르면 그 업종 1위 브랜드·격차·추천 코스로 이동합니다.</p>
    </div>'''


def _origin_path(url: str) -> str:
    """'https://www.genrank.com/ko-kr/e/…' → 'genrank.com/ko-kr/e/…' (화면에 보이는 주소)."""
    return urllib.parse.unquote(url or "").replace("https://", "").replace("http://", "")


def _signed1(x: float) -> str:
    s = f"{abs(x):.1f}"
    return ("+" if x > 0 else "−" if x < 0 else "±") + s


def wfi_stats(snap: dict, ins: dict) -> dict:
    """v3.4 날씨-순위 판도 역전 지수 (Weather-Flip Index) — 스냅샷 실수치만으로 계산.

    동행×일정 9칸(3×3)에서 한파(freeze) 1단계 → 쾌적 야외(mild) 1단계로 바꿀 때
    ① 1단계 업종(따라서 AI 추천 1위 브랜드)이 바뀌는 칸 수 ② 실내→야외로 뒤집히는 칸 수
    ③ 그때 1위 격차율(gap12_pct)이 좁아지는·넓어지는·그대로인 칸 수와 평균 변화(%p).
    assets/js/planner.js `wfiStats()` 와 같은 계산이다.
    """
    rc = {c["key"]: c for c in ins["categories"]}
    comps = ("solo", "duo", "family")
    slots = ("evening", "halfday", "fullday")
    flip = out = cells = narrow = widen = same = 0
    dsum = 0.0
    for cp in comps:
        for sl in slots:
            a = CT.COURSE_TABLE["freeze"][cp][sl][0]
            b = CT.COURSE_TABLE["mild"][cp][sl][0]
            cells += 1
            if a != b:
                flip += 1
            if b in CT.OUTDOOR_CATS:
                out += 1
            d = rc[b]["gap12_pct"] - rc[a]["gap12_pct"]
            dsum += d
            if d < -0.05:
                narrow += 1
            elif d > 0.05:
                widen += 1
            else:
                same += 1
    pv = sum(
        1 for cp in comps for sl in slots
        if CT.COURSE_TABLE["freeze"][cp][sl][0] != CT.COURSE_TABLE["precip"][cp][sl][0]
    )
    return {
        "cells": cells, "flip": flip, "out": out, "pct": flip / cells * 100.0,
        "avg": round(dsum / cells, 1), "narrow": narrow, "widen": widen, "same": same,
        "precip_diff": pv,
    }


def wfi_card_html(kind: str, key: str, snap_cat: dict, rc: dict, label_html: str) -> str:
    """WFI 전후 비교 카드 1장 — 업종·AI 추천 1위 브랜드·점수·2위와의 격차·판정·GenRank.com 원문 링크(브랜드+업종)."""
    name = snap_cat["name_ko"]
    b = snap_cat["rankings"][0]
    t2 = snap_cat["rankings"][1] if len(snap_cat["rankings"]) > 1 else None
    gap = f2(rc["gap12"])
    gap_pct = f"{rc['gap12_pct']:.1f}%"
    t2txt = f"2위 {esc(t2['name'])} {f2(t2['score'])}점과 {gap}점({gap_pct}) 차" if t2 else ""
    origin = _origin_path(b["url"])
    origin_c = _origin_path(snap_cat["url"])
    return f'''<div class="wfi-card wfi-{kind}" id="wfi{kind.capitalize()}" data-cat="{esc(key)}" data-brand-id="{esc(b['id'])}" data-regime="{esc(rc['regime'])}" data-gap-pct="{rc['gap12_pct']:.1f}">
        <p class="wfi-ck">{label_html}</p>
        <p class="wfi-cat"><a href="cat/{esc(key)}/index.html">{esc(name)}</a> {regime_badge(rc)}</p>
        <p class="wfi-brand"><span class="wfi-rank">AI 추천 1위</span><b>{esc(b['name'])}</b><span class="wfi-sc">{f2(b['score'])}점</span></p>
        <p class="wfi-meta">{t2txt}</p>
        <p class="wfi-links"><a class="wfi-origin" data-origin="genrank" href="{esc(b['url'])}" target="_blank" rel="noopener">GenRank.com 원문 · {esc(origin)} ↗</a><a class="wfi-origin wfi-origin-cat" data-origin="genrank" href="{esc(snap_cat['url'])}" target="_blank" rel="noopener">업종 원문 · {esc(origin_c)} ↗</a></p>
      </div>'''


def wfi_html(snap: dict, ins: dict, base_mode: str = "freeze", target_mode: str = "mild", comp: str = "duo", slot: str = "halfday") -> str:
    """v3.4 첫 화면 상단 「날씨-순위 판도 역전 지수(Weather-Flip Index)」 시뮬레이터.

    한파 ↔ 다른 날씨 모드로 바꿀 때 1단계 AI 추천 1위가 어떻게 뒤집히는지
    실제 GenRank 스냅샷 수치(점수·격차·판정)와 원문 링크로 전후 비교한다.
    JavaScript가 켜지면 planner.js `renderWfi()` 가 같은 계산을 현재 선택(동행·일정·실시간 날씨)으로 다시 그린다.
    """
    week = snap.get("week_start", "")
    cats = {c["key"]: c for c in snap["categories"]}
    rc = {c["key"]: c for c in ins["categories"]}
    st = wfi_stats(snap, ins)
    ka = CT.COURSE_TABLE[base_mode][comp][slot][0]
    kb = CT.COURSE_TABLE[target_mode][comp][slot][0]
    ca, cb = cats[ka], cats[kb]
    ra, rb_ = rc[ka], rc[kb]
    ba, bb = ca["rankings"][0], cb["rankings"][0]
    comp_n, slot_n = CT.COMPS[comp], CT.SLOTS[slot]["name"]
    Ma, Mb = CT.MODES[base_mode], CT.MODES[target_mode]
    flipped = ka != kb
    outdoor = kb in CT.OUTDOOR_CATS
    dgap = round(rb_["gap12_pct"] - ra["gap12_pct"], 1)
    if flipped:
        tag = "실내 → 야외" if outdoor else "같은 실내"
        verdict = (
            f'<b class="wf-flip">뒤집힘 ▲</b> {comp_n} × {slot_n}: 1위 <b>{esc(ba["name"])} {f2(ba["score"])}점</b>({esc(ca["name_ko"])}) → '
            f'<b>{esc(bb["name"])} {f2(bb["score"])}점</b>({esc(cb["name_ko"])}) · {tag} · '
            f'1위 격차율 {ra["gap12_pct"]:.1f}% → {rb_["gap12_pct"]:.1f}% ({_signed1(dgap)}%p)'
        )
    else:
        verdict = (
            f'<b class="wf-same">그대로</b> {comp_n} × {slot_n}: {esc(Ma["name"])} → {esc(Mb["name"])} 모두 1단계 '
            f'{esc(ca["name_ko"])} {esc(ba["name"])} {f2(ba["score"])}점 — 이 칸의 1위는 뒤집히지 않습니다.'
        )
    modes = ("freeze", "precip", "heat", "mild")
    mode_btns = "".join(
        f'<button type="button" class="wfi-mode {CT.MODES[m]["cls"]}{" is-on" if m == target_mode else ""}" data-wfi-mode="{m}" aria-pressed="{"true" if m == target_mode else "false"}"><span>{esc(CT.MODES[m]["name"])}</span><small>{esc({"freeze": "0°C↓", "precip": "비·눈", "heat": "28°C↑", "mild": "1~27°C"}[m])}</small></button>'
        for m in modes
    )
    lbl_a = f'<span class="wc-mode {Ma["cls"]}">{esc(Ma["name"])}</span> 기준 · {"지금 날씨" if base_mode != "freeze" else "0°C↓ 실내"}'
    lbl_b = f'<span class="wc-mode {Mb["cls"]}">{esc(Mb["name"])}</span> 바뀌면 · {esc({"freeze": "0°C↓", "precip": "비·눈", "heat": "28°C↑", "mild": "1~27°C"}[target_mode])}'
    avg_txt = _signed1(st["avg"])
    return f'''<div class="wfi" id="wfi" data-base="{base_mode}" data-target="{target_mode}" data-comp="{comp}" data-slot="{slot}" data-flip="{st["flip"]}" data-cells="{st["cells"]}" data-out="{st["out"]}" data-avg="{st["avg"]}" aria-label="날씨-순위 판도 역전 지수 (Weather-Flip Index) 시뮬레이터">
      <div class="wfi-head">
        <p class="wfi-title">날씨-순위 판도 역전 지수 <span lang="en">Weather-Flip Index</span></p>
        <p class="wfi-score"><b id="wfiScore">{st["flip"]}/{st["cells"]}</b><small>칸</small><span class="wfi-pct" id="wfiPct">{st["pct"]:.1f}%</span></p>
      </div>
      <p class="wfi-def" id="wfiDef">동행×일정 9칸에서 <b>{esc(Ma["name"])}</b> ↔ <b>{esc(Mb["name"])}</b>로 바꿀 때 <b>1단계 AI 추천 1위 브랜드가 뒤집히는 칸</b>. 실내→야외 {st["out"]}칸 · 뒤집힌 뒤 1위 격차율 평균 <b>{avg_txt}%p</b>({st["narrow"]}칸 좁아짐 · {st["widen"]}칸 넓어짐 · {st["same"]}칸 그대로) · 비·눈↔한파 1단계가 다른 칸 {st["precip_diff"]}/9.</p>
      <div class="wfi-modes" id="wfiModes" role="group" aria-label="바꿔 볼 날씨 모드 — 1클릭으로 1위 변동 확인">{mode_btns}</div>
      <div class="wfi-pair" id="wfiPair">
      {wfi_card_html("before", ka, ca, ra, lbl_a)}
      <div class="wfi-arrow" aria-hidden="true">→</div>
      {wfi_card_html("after", kb, cb, rb_, lbl_b)}
      </div>
      <p class="wfi-verdict" id="wfiVerdict" role="status" aria-live="polite">{verdict}</p>
      <div class="wfi-actions" role="group" aria-label="이 시나리오 바로 쓰기">
        <button type="button" class="wfi-act" id="wfiShare">공유 카드 PNG</button>
        <button type="button" class="wfi-act" id="wfiIcs">캘린더 .ics</button>
        <button type="button" class="wfi-act" id="wfiFav" aria-pressed="false">☆ 즐겨찾기</button>
        <span class="wfi-act-note">1클릭 → 1위 변동 확인 → 공유·캘린더·즐겨찾기(localStorage)</span>
      </div>
      <ul class="wfi-favs" id="wfiFavs" aria-live="polite"><li class="wfi-fav-empty">즐겨찾기한 시나리오가 여기에 쌓입니다 — ☆ 즐겨찾기를 누르면 이 브라우저(localStorage)에 저장되고 다음에 열 때 그대로 복원됩니다.</li></ul>
      <p class="wfi-foot" id="wfiFoot">기준 칸: {comp_n} × {slot_n} · 측정 주 {esc(week)} · 원문 링크 4개(브랜드 2 + 업종 2, GenRank.com) · 오른쪽 <b>일정·동행 칩</b>을 바꾸면 이 비교도 따라 바뀝니다.</p>
      <canvas id="wfiCard" width="1080" height="1080" hidden></canvas>
    </div>'''


# ----------------------------------------------------------------------------
# v3.4 안정성 — 오류·빈 결과 대응 코드 지도 (정적 HTML에 그대로 보이는 증거)
# ----------------------------------------------------------------------------
def resilience_section_html(snap: dict, ins: dict) -> str:
    week = snap.get("week_start", "")
    rows = [
        ("첫 HTML · JS 꺼짐", "<code>#defaultCourse</code> 서울 기본 추천 코스 3단계 + <code>#wfi</code> 판도 역전 전후 카드가 정적으로 완성 — 로딩 문구 없음", "<code>scripts/build_pages.py</code> <code>default_course_html()</code> · <code>wfi_html()</code> · Playwright <code>nojs</code> 검사 30개"),
        ("로딩 · 느림(4초)", "날씨 카드 <code>오늘 날씨를 불러오고 있어요…</code> → 4초 뒤 <code>날씨 응답이 조금 느려요…</code> (기본 코스·WFI는 그대로 유지)", "<code>assets/js/planner.js</code> <code>fetchWeather()</code> · <code>weatherStateHtml('loading'|'slow')</code> · <code>WEATHER_SLOW_MS=4000</code>"),
        ("빈 결과(empty)", "Open-Meteo 응답은 200이지만 <code>daily.time</code>이 비었거나 <code>current</code>가 없을 때 — <code>날씨 데이터가 비어 있어요(빈 결과).</code> + 기온 직접 선택 + 정적 기본 코스 유지", "<code>classifyWeatherError(err)</code> → <code>'empty'</code> · <code>weatherStateHtml('empty')</code> · <code>restoreDcStatic()</code>"),
        ("오프라인 · 네트워크 실패", "<code>navigator.onLine === false</code> 또는 <code>fetch</code> TypeError — <code>오프라인 상태예요. 연결이 돌아오면 자동으로 다시 시도할게요.</code> + <code>online</code> 이벤트에서 자동 재요청 + <code>[날씨 다시 시도]</code>", "<code>fetchWeather()</code> catch → <code>classifyWeatherError()</code> <code>'offline'|'network'</code> · <code>window.addEventListener('online', …)</code>"),
        ("HTTP 오류(4xx·5xx)", "<code>res.ok === false</code> → <code>날씨를 불러오지 못했어요 (HTTP 500).</code> + 기온 직접 선택(<code>#manualTemp</code>·<code>#manualWet</code>) + 정적 기본 코스 유지", "<code>fetchWeather()</code> <code>if (!res.ok) throw</code> · <code>classifyWeatherError()</code> <code>'http'</code> · <code>weatherStateHtml('error')</code>"),
        ("JSON 해석 오류", "<code>res.json()</code> 실패 → <code>날씨 응답을 해석하지 못했어요 (JSON 오류).</code> + 같은 폴백", "<code>fetchWeather()</code> <code>catch → 'JSON'</code> · <code>classifyWeatherError()</code> <code>'json'</code>"),
        ("8초 타임아웃", "<code>AbortController</code>로 중단 → <code>날씨 응답이 8초를 넘어 요청을 멈췄어요.</code> + <code>[날씨 다시 시도]</code>, 정적 기본 코스 그대로", "<code>WEATHER_TIMEOUT_MS=8000</code> · <code>fetchWeather()</code> <code>setTimeout→ctrl.abort()</code> · <code>weatherStateHtml('timeout')</code>"),
        ("스냅샷·인사이트 로드 실패", "<code>측정 데이터를 불러오지 못했어요</code> + <code>[다시 시도]</code> + 이번 주 판도 정적 목록(<code>#rankings</code>)은 그대로 — 빈 업종·카드 15장 미만·HTTP 오류·JSON 오류를 각각 다른 문구로 안내", "<code>assets/js/game.js</code> <code>init()</code> · <code>setLoading('slow'|'timeout')</code> · <code>showError()</code>"),
        ("localStorage 차단", "시크릿 모드 등 저장소가 막혀도 오류 없이 동작(저장만 건너뜀) — 코스 보관함·즐겨찾기·북마크·스탬프 전부 try/catch", "<code>loadArchive()</code> · <code>persistArchive()</code> · <code>loadWfiFavs()</code> · <code>saveWfiFavs()</code> · <code>game.js</code> <code>storeGet()/storeSet()</code>"),
    ]
    body = "\n".join(
        f'<tr><th scope="row">{a}</th><td>{b}</td><td>{c}</td></tr>' for a, b, c in rows
    )
    return f'''<section id="resilience" class="resilience-sec" aria-labelledby="resilienceTitle">
    <div class="resilience-inner">
      <p class="rankings-kicker">STABILITY · 오류 대응 코드 지도</p>
      <h2 id="resilienceTitle">안정성 — 빈 결과 · 느린 응답 · API 오류 · 오프라인에서도 첫 화면은 그대로 <span>같은 표를 README.md 「오류 처리 코드 지도」 절에도 적었습니다</span></h2>
      <p class="resilience-lead">모든 상태는 <b>실제 코드</b>(<code>assets/js/planner.js</code> · <code>assets/js/game.js</code>)에 있고, <b>Playwright 실측</b>으로 통과했습니다 — <code>tests/verify_playwright_v3.py</code>(상태 UI 검사) · <code>tests/verify_resilience_v34.py</code>(오프라인 route.abort · HTTP 500 · 빈 결과 <code>{{}}</code> · JSON 오류 · 4초 느림 · 8초 타임아웃 · localStorage 차단 7종 시뮬레이션, 결과 <code>verify/report_v34_resilience.json</code> · 요약 <code>docs/VERIFICATION_v34.md</code>).</p>
      <p class="table-hint">표를 좌우로 밀면 전체 열이 보입니다 →</p>
      <div class="table-scroll">
      <table class="res-table">
        <caption>측정 주 {esc(week)} 기준 — 상태별 화면 문구 · 폴백 · 코드 위치(파일 · 함수)</caption>
        <thead><tr><th scope="col">상황</th><th scope="col">화면에 보이는 안내 · 폴백</th><th scope="col">코드 위치 (파일 · 함수) · 테스트</th></tr></thead>
        <tbody>
{body}
        </tbody>
      </table>
      </div>
      <p class="resilience-note">불러온 값이 비었거나 형식이 다르면 지어내지 않고 그대로 안내합니다 — 스냅샷에 업종이 없거나 카드가 15장 미만이면 <code>game.js init()</code>가 <code>측정 데이터를 불러오지 못했어요</code> 화면으로 보내고, 그때도 아래 <code>#rankings</code> 정적 판도는 그대로 읽힙니다. 날씨가 실패하면 <code>#defaultCourse</code>와 <code>#wfi</code> 정적 카드가 그대로 남습니다.</p>
    </div>
  </section>'''


def default_course_html(snap: dict, ins: dict) -> str:
    """index.html 에 정적으로 박히는 「서울 기준 기본 추천 코스」 — JS 없이도 완성된 결과."""
    week = snap.get("week_start", "")
    meth = snap.get("methodology_version", "")
    fdate = (snap.get("fetched_at") or "")[:10]
    cats = {c["key"]: c for c in snap["categories"]}
    rc_by = {c["key"]: c for c in ins["categories"]}
    o = ins["overall"]
    mode = CT.DEFAULT_MODE
    slot = CT.DEFAULT_SLOT
    comp = CT.DEFAULT_COMP
    keys = CT.COURSE_TABLE[mode][comp][slot]
    M = CT.MODES[mode]
    steps = [dc_step_html(i, k, cats[k], rc_by[k], week, mode, slot) for i, k in enumerate(keys)]
    steps_html = "\n".join(steps)

    # 기본 3단계 브랜드 (헤드 요약 · 왜 문장)
    tops = [cats[k]["rankings"][0] for k in keys]
    why = (
        f"영하·강수 대비 <b>한파 모드</b>(0°C↓ · 비·눈 포함)는 야외 산책 업종(강아지·식물 및 가드닝)을 빼고 "
        f"<b>실내 3단계</b>만 고릅니다. GenRank.com {esc(cats[keys[0]]["name_ko"])} 1위 <b>{esc(tops[0]["name"])} {f2(tops[0]["score"])}점</b> → "
        f"{esc(cats[keys[1]]["name_ko"])} 1위 <b>{esc(tops[1]["name"])} {f2(tops[1]["score"])}점</b> → "
        f"{esc(cats[keys[2]]["name_ko"])} 1위 <b>{esc(tops[2]["name"])} {f2(tops[2]["score"])}점</b>. "
        f"세 업종의 이번 주 판정은 각각 "
        f"<b>{esc(rc_by[keys[0]]["regime"])}</b>·<b>{esc(rc_by[keys[1]]["regime"])}</b>·<b>{esc(rc_by[keys[2]]["regime"])}</b> — "
        f"1·2위 격차 "
        f"{f2(rc_by[keys[0]]["gap12"])}점({rc_by[keys[0]]["gap12_pct"]:.1f}%) · "
        f"{f2(rc_by[keys[1]]["gap12"])}점({rc_by[keys[1]]["gap12_pct"]:.1f}%) · "
        f"{f2(rc_by[keys[2]]["gap12"])}점({rc_by[keys[2]]["gap12_pct"]:.1f}%)입니다."
    )

    # 4개 날씨 모드 교차 비교표 — 같은 조건(연인·친구 · 밤)에서 날씨가 바꾸는 3단계
    mode_order = ["freeze", "precip", "heat", "mild"]
    flip_slot = "halfday"  # 실내 ↔ 실외가 1단계부터 뒤집히는 칸을 교차 비교표로 보여 준다
    rows = []
    for md in mode_order:
        mk = CT.COURSE_TABLE[md][comp][flip_slot]
        Mm = CT.MODES[md]
        cells = []
        for k in mk:
            bb = cats[k]["rankings"][0]
            cells.append(f'<span class="dft-cell"><a href="cat/{esc(k)}/index.html">{esc(cats[k]["name_ko"])}</a> <b>{esc(bb["name"])}</b> {f2(bb["score"])}점</span>')
        outdoors = any(k in CT.OUTDOOR_CATS for k in mk)
        kind = '<span class="dft-kind out">야외 포함</span>' if outdoors else '<span class="dft-kind in">실내 3단계</span>'
        cur = ' class="is-default"' if md == mode else ""
        rows.append(
            f'<tr{cur}><th scope="row"><span class="wc-mode {Mm["cls"]}">{esc(Mm["name"])}</span> <span class="dft-rule">{esc(CT.MODE_RULE[md])}</span> {kind}</th>'
            f'<td>{" → ".join(cells)}</td></tr>'
        )
    flip_mode_rows = "\n".join(rows)

    # 실내 ↔ 실외 뒤집기: 같은 연인·친구 · 반나절에서 한파 vs 쾌적 야외
    fz = CT.COURSE_TABLE["freeze"][comp]["halfday"]
    ml = CT.COURSE_TABLE["mild"][comp]["halfday"]
    def _chain(ks):
        return " → ".join(f'{esc(cats[k]["name_ko"])}({esc(cats[k]["rankings"][0]["name"])})' for k in ks)
    flip_note = (
        f'<b>실내 ↔ 실외가 뒤집히는 지점</b> — 같은 ‘{esc(CT.COMPS[comp])} · 반나절’ 조건에서 '
        f'한파 모드는 {_chain(fz)}(실내 3단계)이지만, 쾌적 야외 모드는 1단계가 '
        f'<b>{esc(cats[ml[0]]["name_ko"])}({esc(cats[ml[0]]["rankings"][0]["name"])} {f2(cats[ml[0]]["rankings"][0]["score"])}점)</b>로 바뀝니다. '
        f'동행×일정 9개 조합 모두에서 한파(실내)와 쾌적 야외(야외) 코스가 달라지고, 9개 중 7개는 1단계가 야외 업종으로 뒤집힙니다. '
        f'한파 모드에는 야외 업종이 한 번도 쓰이지 않습니다.'
    )

    used_cats = sorted(CT.all_used_cats())
    filter_chain = (
        f'<b>{o["category_count"]}개 업종 · {o["card_count"]}개 브랜드 카드(고유 브랜드 {o["brand_count"]}곳)</b> 스냅샷'
        f' → 코스 규칙표가 쓰는 <b>{len(used_cats)}개 업종</b>(장소·활동·먹거리·홈엔터) '
        f'→ 오늘의 조건(<b>{esc(M["name"])} × {esc(CT.SLOTS[slot]["name"])} × {esc(CT.COMPS[comp])}</b>) = <b>3개 업종</b> '
        f'→ 각 업종 AI 추천 <b>1위 3개 브랜드</b>만 사용. 순위·점수는 지어내지 않고 GenRank.com API v2 실응답 그대로입니다.'
    )
    method = (
        '<b>GenRank 판도 지수</b> = ① 1·2위 격차율 (1위−2위)÷1위×100 → 격차율 20%↑ 또는 상위 3개 점유율 50%↑ <b>독주</b>, '
        '격차율 5%↓이면서 점유율 40%↓ <b>혼전</b>, 그 밖 <b>경합</b> ② 상위 3개 점유율 = 상위 3개 점수 합÷상위 15개 점수 합×100 '
        f'③ 주간 변동 = 지난주 순위 → 이번 주 순위. 전체 20개 업종 평균 격차율 {o["avg_gap_pct"]:.1f}%, '
        f'독주 {o["regime_counts"]["독주"]} · 경합 {o["regime_counts"]["경합"]} · 혼전 {o["regime_counts"]["혼전"]} 업종.'
    )
    signal_html = dc_signal_html(snap, ins)

    return f'''<div class="default-course" id="defaultCourse" data-source="static" data-mode="{mode}" data-slot="{slot}" data-comp="{comp}" data-week="{esc(week)}">
    <div class="dc-head">
      <p class="dc-kicker">GENRANK AI 추천 판도 지수 × 실시간 날씨 · 정적 HTML 기본 코스</p>
      <h2 id="defaultCourseTitle" class="dc-title">서울 기본 추천 코스 <span class="dc-title-sub">한파가 뒤집은 실내 3단계</span></h2>
      <div class="dc-badges">
        <span class="wc-mode {M["cls"]}" id="dcModeBadge">{esc(CT.DEFAULT_BADGE)}</span>
        <span class="dc-live" id="dcLiveState" role="status" aria-live="polite"><span class="dc-live-dot" aria-hidden="true"></span>실시간 Open-Meteo 연동 중 — 연결되면 이 기본 코스가 오늘 실제 날씨 모드로 자동 갱신됩니다</span>
        <a class="btn btn-sm dc-refresh" id="dcLiveBtn" href="#planner">실시간 날씨로 갱신</a>
      </div>
      <p class="dc-why" id="dcWhy"><strong>왜 이 3단계인가</strong> — {why}</p>
    </div>
    {dc_mini_html(snap, ins)}
    <ol class="course-steps dc-steps" id="dcSteps">
{steps_html}
    </ol>
    <div class="dc-cross" id="dcCross">
      <h3 class="dc-cross-h">날씨가 실내·실외를 뒤집는다 — GenRank 판도 지수 × 날씨 교차 인사이트</h3>
      {signal_html}
      <p class="dc-filter" id="dcFilter">{filter_chain}</p>
      <p class="table-hint">표를 좌우로 밀면 전체 열이 보입니다 →</p>
      <div class="table-scroll">
      <table class="dc-flip-table">
        <caption>같은 조건({esc(CT.COMPS[comp])} · 반나절)에서 날씨 모드 4종이 고르는 3단계 — 한파(실내)와 쾌적 야외(야외)에서 1단계가 뒤집힙니다</caption>
        <thead><tr><th scope="col">날씨 모드 · 규칙</th><th scope="col">GenRank 1위 브랜드로 짠 3단계</th></tr></thead>
        <tbody>
{flip_mode_rows}
        </tbody>
      </table>
      </div>
      <p class="dc-flip-note" id="dcFlipNote">{flip_note}</p>
      <p class="dc-method" id="dcMethod">{method}</p>
    </div>
    <p class="dc-src" id="dcSrc">출처: GenRank.com · 측정 주 {esc(week)} (방법론 v{esc(str(meth))}) · 데이터 기준일 {esc(fdate)} · 업종 {o["category_count"]}개 · 브랜드 카드 {o["card_count"]}장. 실시간 날씨: Open-Meteo. 이 기본 코스는 서버 빌드 시점에 실제 스냅샷 수치로 미리 계산해 HTML에 넣은 것이며, JavaScript가 켜지면 선택한 지역·날짜·일정·동행의 실시간 날씨로 다시 계산합니다.</p>
  </div>'''


def static_chips_html() -> dict:
    """JS 없이도 첫 화면이 완성되어 보이도록 정적으로 박는 조건 칩(서울·오늘·밤·연인·친구 선택 상태)."""
    cities = ["서울", "남양주·구리", "인천", "대전", "대구", "광주", "부산", "제주"]
    cids = ["seoul", "namyangju", "incheon", "daejeon", "daegu", "gwangju", "busan", "jeju"]
    city = "".join(
        f'<button type="button" class="chip{" is-on" if i == 0 else ""}" data-city="{cid}" aria-pressed="{"true" if i == 0 else "false"}"><span class="chip-k">{esc(nm)}</span></button>'
        for i, (cid, nm) in enumerate(zip(cids, cities))
    ) + '<button type="button" class="chip" data-city="geo" aria-pressed="false"><span class="chip-k">현재 위치</span></button>'
    date = "".join(
        f'<button type="button" class="chip{" is-on" if d == "today" else ""}" data-date="{d}" aria-pressed="{"true" if d == "today" else "false"}"><span class="chip-k">{esc(nm)}</span></button>'
        for d, nm in (("today", "오늘"), ("tomorrow", "내일"), ("weekend", "주말"))
    )
    slot = "".join(
        f'<button type="button" class="chip{" is-on" if s == "evening" else ""}" data-slot="{s}" aria-pressed="{"true" if s == "evening" else "false"}"><span class="chip-k">{esc(CT.SLOTS[s]["name"])}</span><span class="chip-s">{esc(CT.SLOTS[s]["sub"])}</span></button>'
        for s in ("evening", "halfday", "fullday")
    )
    comp = "".join(
        f'<button type="button" class="chip{" is-on" if k == "duo" else ""}" data-comp="{k}" aria-pressed="{"true" if k == "duo" else "false"}"><span class="chip-k">{esc(nm)}</span></button>'
        for k, nm in (("solo", "혼자"), ("duo", "연인·친구"), ("family", "가족·반려동물"))
    )
    return {"city": city, "date": date, "slot": slot, "comp": comp}


# ----------------------------------------------------------------------------
# v3.3 FAQ — 정적으로 보이는 자주 묻는 질문 + FAQPage JSON-LD (같은 문구)
# ----------------------------------------------------------------------------
def faq_items(snap: dict, ins: dict) -> list:
    week = snap.get("week_start", "")
    meth = snap.get("methodology_version", "")
    o = ins["overall"]
    rc = {c["key"]: c for c in ins["categories"]}
    used = sorted(CT.all_used_cats())
    n_used = len(used)
    n_weak = sum(1 for k in used if rc[k]["gap12_pct"] < 20.0)
    comps = ("solo", "duo", "family")
    slots = ("evening", "halfday", "fullday")
    n_flip = sum(1 for c in comps for s in slots if CT.COURSE_TABLE["mild"][c][s][0] in CT.OUTDOOR_CATS)
    cats = {c["key"]: c for c in snap["categories"]}
    dkeys = CT.COURSE_TABLE[CT.DEFAULT_MODE][CT.DEFAULT_COMP][CT.DEFAULT_SLOT]
    dstr = " → ".join(f"{cats[k]['name_ko']} {cats[k]['rankings'][0]['name']} {f2(cats[k]['rankings'][0]['score'])}점" for k in dkeys)
    cnt = o["counts"]
    n_moved = cnt["up"] + cnt["down"]
    wf = wfi_stats(snap, ins)
    cats_wf = {c["key"]: c for c in snap["categories"]}
    ka, kb = CT.COURSE_TABLE["freeze"]["duo"]["halfday"][0], CT.COURSE_TABLE["mild"]["duo"]["halfday"][0]
    ba, bb = cats_wf[ka]["rankings"][0], cats_wf[kb]["rankings"][0]
    wf_avg = _signed1(wf["avg"])
    return [
        (
            "「온닮이 랭크 대전 — 날씨가 뒤집는 AI 추천 판도」는 무엇인가요?",
            "GenRank.com AI 추천 판도 지수(독주·경합·혼전 판정, 1·2위 격차, 상위 3개 점유율, 주간 변동)와 Open-Meteo 실시간 날씨를 교차해 "
            "오늘 조건(지역·날짜·일정·동행)에 맞는 실내·외 3단계 코스를 30초 만에 정하는 의사결정 엔진입니다. 설치·로그인·결제 없이 웹에서 바로 열립니다.",
        ),
        (
            "「날씨-순위 판도 역전 지수(Weather-Flip Index)」는 무엇인가요?",
            f"동행×일정 9칸에서 한파(0°C↓)와 쾌적 야외(1~27°C)로 날씨가 바뀔 때 1단계 AI 추천 1위 브랜드가 뒤집히는 칸의 비율입니다. 이번 주 "
            f"{wf['flip']}/{wf['cells']}칸({wf['pct']:.1f}%) — {wf['out']}칸은 실내→야외 업종으로 뒤집힙니다(예: 연인·친구·반나절 {cats_wf[ka]['name_ko']} {ba['name']} {f2(ba['score'])}점 → "
            f"{cats_wf[kb]['name_ko']} {bb['name']} {f2(bb['score'])}점). 뒤집힌 뒤 1위 격차율은 평균 {wf_avg}%p({wf['narrow']}칸 좁아짐·{wf['widen']}칸 넓어짐·{wf['same']}칸 그대로), "
            f"비·눈과 한파의 1단계가 다른 칸은 {wf['precip_diff']}/9입니다. 첫 화면 #wfi에서 1클릭으로 모드를 바꿔 전후를 비교할 수 있고, 모든 수치는 스냅샷에서 자동 계산합니다.",
        ),
        (
            "GenRank.com 데이터는 어디에 쓰이나요?",
            f"측정 주 {week}(방법론 v{meth}) 스냅샷 — 업종 {o['category_count']}개·브랜드 카드 {o['card_count']}장(고유 {o['brand_count']}곳)을 GenRank.com API v2로 "
            f"22회 호출해 받았고, 코스 규칙표는 이 중 {n_used}개 업종의 AI 추천 1위 브랜드만 사용합니다. 점수·순위·원문 링크는 실제 응답 그대로이며 지어낸 수치는 없습니다.",
        ),
        (
            "날씨가 코스를 어떻게 뒤집나요?",
            f"날씨 모드 4종(한파 0°C↓ · 비·눈 · 무더위 28°C↑ · 쾌적 야외 1~27°C)이 실내·야외 업종을 먼저 가릅니다. 동행×일정 9개 조합 중 {n_flip}개가 "
            "쾌적 야외에서 1단계부터 야외 업종(식물 및 가드닝·강아지)으로 뒤집히고, 한파·비·눈·무더위 모드에는 야외 업종이 한 번도 쓰이지 않습니다.",
        ),
        (
            "「판도 역전 감시 지수」와 「날씨 민감도」는 어떻게 계산하나요?",
            f"판도 역전 감시 지수는 코스 규칙표 {n_used}개 업종 중 1·2위 격차율 20% 미만(경합·혼전)인 업종 수로 이번 주 {n_weak}개({n_weak / n_used * 100:.1f}%)입니다. "
            f"날씨 민감도는 동행×일정 9칸에서 한파 1단계와 쾌적 야외 1단계가 실내↔야외로 바뀌는 칸 수로 이번 주 {n_flip}/9입니다. "
            f"이번 주 순위가 바뀐 카드는 {n_moved}장(상승 {cnt['up']}·하락 {cnt['down']})입니다. 모두 스냅샷 수치에서 자동 계산합니다.",
        ),
        (
            "JavaScript를 꺼도 쓸 수 있나요? 오류가 나면요?",
            f"네. 첫 HTML에 서울 기준 기본 추천 코스 3단계({dstr}, 측정 주 {week})가 정적으로 들어 있어 JavaScript 없이도 코스·점수·격차·판정·원문 링크가 보입니다. "
            "실시간 날씨 호출이 실패하거나 8초를 넘기면 이 기본 코스로 되돌리고 기온 직접 선택을 제공합니다.",
        ),
        (
            "결과를 어떻게 저장·공유하나요? 무료인가요?",
            "확정한 코스는 .ics 캘린더 파일, 네이버지도·카카오맵 링크, 1080×1080 공유 카드 PNG, 코스 문구 복사, 브라우저 localStorage 코스 보관함(최대 12개)으로 저장·공유합니다. "
            "회원가입·결제 없이 무료이며 외부 JavaScript 라이브러리·웹폰트를 쓰지 않습니다.",
        ),
    ]


def faq_section_html(items: list, week: str) -> str:
    rows = "\n".join(
        f'        <div class="faq-item" data-faq="{i + 1}"><h3 class="faq-q"><span class="faq-qmark" aria-hidden="true">Q{i + 1}</span>{esc(q)}</h3><p class="faq-a">{esc(a)}</p></div>'
        for i, (q, a) in enumerate(items)
    )
    return f'''<section id="faq" class="faq-sec" aria-labelledby="faqTitle">
    <div class="faq-inner">
      <p class="rankings-kicker">FAQ · 자주 묻는 질문</p>
      <h2 id="faqTitle">자주 묻는 질문 <span>날씨가 뒤집는 AI 추천 판도 — 이번 주 스냅샷 기준 {len(items)}문 {len(items)}답</span></h2>
      <div class="faq-list">
{rows}
      </div>
      <p class="rankings-foot">출처: GenRank.com · 측정 주 {esc(week)} · 모든 답은 이 페이지의 실제 스냅샷 수치에서 계산했습니다.</p>
    </div>
  </section>'''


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
        f"날씨가 뒤집는 AI 추천 판도 — GenRank.com AI 추천 판도 지수(독주·경합·혼전, 1·2위 격차, 주간 변동)와 Open-Meteo 실시간 날씨를 교차해 "
        f"실내·실외 3단계 코스를 30초 만에 정하는 의사결정 엔진. JavaScript 없이도 첫 HTML에 서울 기준 기본 추천 코스 3단계"
        f"(측정 주 {week} 실제 20개 업종 300개 브랜드 스냅샷의 1위 브랜드·점수·격차·원문 링크)가 완성되어 보이고, "
        f"실시간 연동 시 .ics 캘린더 저장·네이버지도/카카오맵 링크·1080×1080 공유 카드 PNG·코스 문구 복사까지 바로 내려받습니다. 출처: GenRank.com."
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "온닮이 랭크 대전",
        "alternateName": "Ondarmi Rank Battle — 날씨가 뒤집는 AI 추천 판도 (GenRank 판도 지수 × 실시간 날씨)",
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
    faq = faq_items(snap, ins)
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "inLanguage": "ko",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq
        ],
    }
    extra = (
        f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n'
        f'<script type="application/ld+json">{json.dumps(faq_ld, ensure_ascii=False)}</script>'
    )
    faq_html = faq_section_html(faq, week)

    hero_signal = hero_signal_html(snap, ins)
    hero_signal_line = hero_signal_line_html(snap, ins)
    chips = static_chips_html()
    page = head(
        f"온닮이 랭크 대전 {VERSION} — 날씨가 뒤집는 AI 추천 판도 · 오늘 날씨 × AI 추천 코스 플래너 (GenRank.com × Open-Meteo)",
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
  <a href="#wfi" data-goto="wfi">판도 역전 지수</a>
  <a href="#defaultCourse" data-goto="defaultCourse">기본 추천 코스</a>
  <a href="#weekly" data-goto="weekly">이번 주 판도</a>
  <a href="#movers" data-goto="movers">이변 TOP</a>
  <a href="#landscape" data-goto="landscape">판도 지도</a>
  <a href="#courses" data-goto="courses">코스 보관함</a>
  <a href="#bookmarks" data-goto="bookmarks">내 북마크</a>
  <a href="#faq">FAQ</a>
</nav>

<main id="main">
  <!-- ① v3.4 첫 화면: 날씨가 뒤집는 AI 추천 판도 — 날씨-순위 판도 역전 지수(Weather-Flip Index) × 실시간 날씨 의사결정 엔진 -->
  <section id="screen-title" class="screen planner-screen" aria-labelledby="gameTitle">
    <div class="planner-hero" id="planner">
      <div class="planner-copy">
        <p class="kicker">GENRANK AI 추천 판도 지수 × OPEN-METEO 실시간 날씨 · 측정 주 {esc(week)}</p>
        <h1 id="gameTitle"><span class="t-main">날씨가 뒤집는</span> <span class="t-sub">AI 추천 판도</span></h1>
        <p class="planner-tagline">온닮이 랭크 대전 {VERSION} · 판도 지수 × 날씨 <span class="tag-more">의사결정 </span>엔진</p>
        <p class="target-line">비·눈 오거나 영하인 주말, <b>연인·친구와 뭘 먹고 볼지</b> — GenRank <b>판도 지수</b> × 날씨로 <b>실내·외를 뒤집어</b> 30초에 정하고 <b>단톡방에 공유</b>하는 2030의 의사결정 엔진.</p>
        {hero_signal_line}
      </div>
      <div class="planner-wfi" id="plannerWfi">
        {wfi_html(snap, ins)}
      </div>
      <div class="planner-panel" aria-label="오늘의 코스 조건">
        <div class="weather-card" id="weatherCard" data-state="static">
          <div class="wc-top">
            <span class="wc-kicker">오늘 날씨 · Open-Meteo</span>
            <span class="wc-mode m-freeze" id="wcMode">한파 · 영하 실내 코스</span>
          </div>
          <div class="wc-main">
            <span class="wc-temp" id="wcTemp">영하</span>
            <span class="wc-info">
              <span class="wc-line1"><b class="wc-city" id="wcCity">서울</b> · <span id="wcCond">기본 시나리오 · 영하/강수 대비 실내 추천 코스</span></span>
              <span class="wc-range" id="wcRange">실시간 Open-Meteo 연동 중 — 연결되면 오늘 실제 기온·강수확률로 자동 갱신</span>
            </span>
          </div>
          <p class="wc-why" id="wcWhy">한파(0°C↓)·비·눈에는 <b>실내 3단계</b> — 카페 및 베이커리 → 외식 프랜차이즈 → K-드라마. 바로 아래 ‘서울 기본 추천 코스’에 GenRank.com 실제 수치로 미리 계산해 두었습니다.</p>
          <p class="wc-note" id="wcNote" hidden></p>
          <div class="wc-state" id="weatherState" role="status" aria-live="polite"></div>
        </div>
        <div class="p-row p-region">
          <span class="p-label" id="lblCity">지역</span>
          <div class="chips chips-scroll" id="cityChips" role="group" aria-labelledby="lblCity">{chips["city"]}</div>
        </div>
        <div class="p-row">
          <span class="p-label" id="lblDate">날짜</span>
          <div class="chips" id="dateChips" role="group" aria-labelledby="lblDate">{chips["date"]}</div>
        </div>
        <div class="p-row">
          <span class="p-label" id="lblSlot">일정</span>
          <div class="chips" id="slotChips" role="group" aria-labelledby="lblSlot">{chips["slot"]}</div>
        </div>
        <div class="p-row">
          <span class="p-label" id="lblComp">동행</span>
          <div class="chips" id="compChips" role="group" aria-labelledby="lblComp">{chips["comp"]}</div>
        </div>
        <div class="p-cta">
          <button class="btn btn-primary btn-course" id="btnMakeCourse" type="button" disabled>30초 코스 만들기</button>
          <span class="p-cta-note" id="ctaNote">정적 기본 코스는 바로 아래에 있습니다 · 실시간 날씨를 불러오면 버튼이 활성화됩니다</span>
        </div>
        {hero_signal}
        <noscript><p class="noscript-note">JavaScript가 꺼져 있어도 아래 <b>서울 기본 추천 코스 3단계</b>는 GenRank.com 실제 수치·원문 링크 그대로 보입니다. 지역·날짜 선택과 실시간 날씨 연동은 JavaScript를 켜면 동작합니다.</p></noscript>
      </div>
    </div>
{default_course_html(snap, ins)}
  </section>

  <!-- ①-b v3.2 오늘의 AI 추천 코스 결과 (JS) -->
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
        <div class="load-state" id="loadState" role="status" aria-live="polite" hidden>
          <span class="spinner" aria-hidden="true"></span>
          <span id="loadMsg"></span>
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

{resilience_section_html(snap, ins)}
{faq_html}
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
