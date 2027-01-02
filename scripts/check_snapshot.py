#!/usr/bin/env python3
"""GenRank 스냅샷·인사이트 검증 스크립트 (API 키 없이 안전하게 동작).

용도:
    python3 scripts/check_snapshot.py            # 검증만 (종료 코드 0 = 통과, 1 = 실패)
    python3 scripts/check_snapshot.py --quiet    # 요약만

GitHub Actions(.github/workflows/update-genrank.yml) 가 새 주 스냅샷을 받기 전·후에
이 스크립트를 실행한다. GENRANK_API_KEY 가 없는 저장소(포크·로컬)에서도 그대로 돌아가며,
API 키·토큰 같은 비밀 값은 읽지도 출력하지도 않는다.

검사 항목 (모두 data/genrank_snapshot.json · data/insights.json 만 읽는다)
  1. 파일 존재 · UTF-8 JSON 파싱
  2. source · week_start · methodology_version · fetched_at 메타
  3. 업종 20개 · 브랜드 카드 300장(고유 브랜드 280곳 이상)
  4. 업종마다 1위~15위 · 점수 내림차순 · rank 1..15 연속
  5. 모든 원문 URL 이 https://www.genrank.com/ko-kr/... 형식
  6. 인사이트 파일: 업종 20개 · overall 지표 · gap12 >= 0
  7. 스냅샷 파일 안에 비밀 값 패턴이 없을 것
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAP_PATH = os.path.join(ROOT, "data", "genrank_snapshot.json")
INS_PATH = os.path.join(ROOT, "data", "insights.json")
KST = timezone(timedelta(hours=9))

EXPECT_CATEGORIES = 20
EXPECT_CARDS = 300
MIN_BRANDS = 280
TOP_N = 15
ORIGIN_PREFIX = "https://www.genrank.com/ko-kr/"
# 비밀 값 패턴은 조각을 이어 붙여 만든다(저장소 위생 검사와 같은 방식).
SECRET_PATTERNS = [
    re.compile(r"gr" + r"k_[A-Za-z0-9]"),
    re.compile(r"sk" + r"-[A-Za-z0-9]{20,}"),
    re.compile(r"gh" + r"p_[A-Za-z0-9]{20,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{20,}"),
]


def fail(msg: str) -> None:
    print("FAIL", msg)
    raise SystemExit(1)


def main() -> None:
    quiet = "--quiet" in sys.argv[1:]
    for p in (SNAP_PATH, INS_PATH):
        if not os.path.isfile(p):
            fail(f"missing file: {os.path.relpath(p, ROOT)}")
    raw = open(SNAP_PATH, encoding="utf-8").read()
    for rx in SECRET_PATTERNS:
        if rx.search(raw):
            fail("snapshot contains a secret-like pattern")
    try:
        snap = json.loads(raw)
        ins = json.loads(open(INS_PATH, encoding="utf-8").read())
    except json.JSONDecodeError as e:
        fail(f"JSON parse error: {e}")

    for k in ("source", "week_start", "methodology_version", "fetched_at"):
        if not snap.get(k):
            fail(f"snapshot meta missing: {k}")
    cats = snap.get("categories")
    if not isinstance(cats, list) or len(cats) != EXPECT_CATEGORIES:
        fail(f"categories: expected {EXPECT_CATEGORIES}, got {len(cats) if isinstance(cats, list) else type(cats).__name__}")

    cards = 0
    brand_ids = set()
    for c in cats:
        key = c.get("key") or "?"
        if not c.get("name_ko"):
            fail(f"{key}: name_ko missing")
        if not str(c.get("url", "")).startswith(ORIGIN_PREFIX + "c/"):
            fail(f"{key}: category url must start with {ORIGIN_PREFIX}c/")
        rr = c.get("rankings") or []
        if len(rr) != TOP_N:
            fail(f"{key}: expected {TOP_N} rankings, got {len(rr)}")
        prev_score = None
        for i, r in enumerate(rr, 1):
            if r.get("rank") != i:
                fail(f"{key}: rank order broken at #{i} (got {r.get('rank')})")
            if not r.get("name") or r.get("score") is None:
                fail(f"{key}: ranking #{i} missing name/score")
            if prev_score is not None and float(r["score"]) > prev_score:
                fail(f"{key}: score not descending at #{i}")
            prev_score = float(r["score"])
            if not str(r.get("url", "")).startswith(ORIGIN_PREFIX + "e/"):
                fail(f"{key}: brand url must start with {ORIGIN_PREFIX}e/")
            cards += 1
            brand_ids.add(r.get("id"))
    if cards != EXPECT_CARDS:
        fail(f"brand cards: expected {EXPECT_CARDS}, got {cards}")
    if len(brand_ids) < MIN_BRANDS:
        fail(f"unique brands: expected >= {MIN_BRANDS}, got {len(brand_ids)}")

    icats = ins.get("categories")
    if not isinstance(icats, list) or len(icats) != EXPECT_CATEGORIES:
        fail(f"insights categories: expected {EXPECT_CATEGORIES}")
    o = ins.get("overall") or {}
    for k in ("category_count", "card_count", "brand_count", "regime_counts", "counts"):
        if k not in o:
            fail(f"insights.overall missing: {k}")
    for c in icats:
        if c.get("gap12") is None or float(c["gap12"]) < 0:
            fail(f"insights {c.get('key')}: gap12 missing/negative")
        if c.get("regime") not in ("독주", "경합", "혼전"):
            fail(f"insights {c.get('key')}: unknown regime {c.get('regime')}")

    week = snap.get("week_start")
    try:
        age = (datetime.now(KST).date() - datetime.strptime(week, "%Y-%m-%d").date()).days
    except Exception:
        age = -1
    if not quiet:
        print(f"OK snapshot: week_start={week} methodology=v{snap.get('methodology_version')} fetched_at={snap.get('fetched_at')}")
        print(f"OK categories={len(cats)} cards={cards} unique_brands={len(brand_ids)} insights_categories={len(icats)}")
        print(f"OK origin urls: all {ORIGIN_PREFIX}* (category c/ + brand e/)")
        print(f"INFO snapshot age: {age} days (weekly cron expected age <= 8)")
    if age > 14:
        print(f"WARN snapshot older than 14 days ({age}d) — next successful fetch will refresh it")


if __name__ == "__main__":
    main()
