#!/usr/bin/env python3
"""GenRank.com API v2 실데이터 수집 스크립트 (온닮이 랭크 대전)

사용:
    GENRANK_API_KEY=... python3 scripts/fetch_genrank.py

- API 키는 환경 변수에서만 읽으며 어떤 파일에도 기록하지 않는다.
- 호출한 실제 응답만으로 data/genrank_snapshot.json 을 만든다(수치 조작 없음).
- 호출 수를 아껴 /categories 1회 + /runs 1회 + 선택 카테고리별 /rankings 1회만 사용한다.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

BASE_URL = "https://www.genrank.com/api/v2"
SITE = "https://www.genrank.com/ko-kr"
LANG = "ko"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT, "data", "genrank_snapshot.json")
TOP_N = 15

# 한국인이 친숙하고 게임 대결이 재미있는 카테고리 20개 (실제 API 응답의 key만 사용)
SELECTED_KEYS = [
    "places-cafes",
    "products-food-coffee",
    "services-restaurant-brands",
    "services-retail-convenience",
    "services-food",
    "software-ecommerce-shopping",
    "software-ecommerce-secondhand",
    "content-tv-kdramas",
    "content-music-kpop",
    "content-tv-anime",
    "content-gaming-mobile",
    "software-ai",
    "software-os-browsers",
    "animals-dogs",
    "animals-cats",
    "animals-plants",
    "places-study-cafes",
    "places-travel-countries",
    "activities-social",
    "products-health-massage",
]

KST = timezone(timedelta(hours=9))


def _key() -> str:
    key = os.environ.get("GENRANK_API_KEY", "").strip()
    if not key:
        sys.exit("GENRANK_API_KEY 환경 변수가 없습니다.")
    return key


API_CALLS = []


def api_get(path: str, params: dict | None = None, retries: int = 3):
    """GenRank API v2 GET (Authorization 헤더는 절대 출력하지 않는다)."""
    if params:
        path = path + "?" + urllib.parse.urlencode(params)
    url = BASE_URL + path
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + _key(),
            "Accept": "application/json",
            "User-Agent": "ondarmi-rank-battle-data/1.0",
        },
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=40) as res:
                API_CALLS.append({"path": path.split("?")[0], "status": res.status})
                return json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and attempt < retries - 1:
                wait = 5 * (attempt + 1)
                print(f"  HTTP {e.code} -> {wait}s 후 재시도 ({path.split('?')[0]})")
                time.sleep(wait)
                continue
            raise
        except urllib.error.URLError:
            if attempt < retries - 1:
                time.sleep(4 * (attempt + 1))
                continue
            raise
    raise RuntimeError("unreachable")


def main() -> None:
    now = datetime.now(KST)
    print("1) /categories?language=ko&limit=1000")
    cats_res = api_get("/categories", {"language": LANG, "limit": 1000})
    cats = {c["key"]: c for c in cats_res.get("categories", [])}

    missing = [k for k in SELECTED_KEYS if k not in cats]
    if missing:
        sys.exit(f"선택한 key가 API 응답에 없습니다: {missing}")

    print("2) /runs?language=ko")
    runs_res = None
    try:
        runs_res = api_get("/runs", {"language": LANG})
    except Exception as e:  # /runs 실패는 치명적이지 않음 (week_start는 rankings 응답에 있음)
        print("  /runs 호출 실패(계속 진행):", type(e).__name__)

    out_categories = []
    week_start = None
    previous_week = None
    methodology = None
    measured_at = None

    for i, key in enumerate(SELECTED_KEYS, 1):
        c = cats[key]
        print(f"[{i:02d}/{len(SELECTED_KEYS)}] /categories/{key}/rankings?language=ko")
        res = api_get(f"/categories/{key}/rankings", {"language": LANG})
        meta = res.get("meta") or {}
        week_start = week_start or res.get("week_start") or meta.get("week_start")
        previous_week = previous_week or res.get("previous_week")
        methodology = res.get("methodology_version") or meta.get("methodology_version")
        measured_at = measured_at or meta.get("measured_at")
        rc = res.get("category") or {}
        rankings = []
        for r in (res.get("rankings") or [])[:TOP_N]:
            slug = r.get("slug") or ""
            rankings.append(
                {
                    "id": r.get("id"),
                    "slug": slug,
                    "name": r.get("name"),
                    "rank": r.get("rank"),
                    "score": float(r.get("score") or 0),
                    "previous_rank": r.get("previous_rank"),
                    "url": f"{SITE}/e/{urllib.parse.quote(slug, safe='')}",
                }
            )
        out_categories.append(
            {
                "key": key,
                "name_ko": rc.get("name_ko") or c.get("name_ko"),
                "name_en": rc.get("name_en") or c.get("name_en"),
                "level": rc.get("level") or c.get("level"),
                "parent_key": c.get("parent_key"),
                "total": res.get("total") or c.get("brands") or len(rankings),
                "questions": c.get("questions"),
                "week_start": res.get("week_start") or week_start,
                "previous_week": res.get("previous_week") or previous_week,
                "url": f"{SITE}/c/{key}",
                "rankings": rankings,
            }
        )
        time.sleep(0.6)  # 예의상 간격

    # /runs 응답에서 최신 주차 정보 보강 (구조가 다르면 조용히 건너뜀)
    runs_summary = None
    if isinstance(runs_res, dict):
        arr = runs_res.get("runs") or runs_res.get("items") or []
        if isinstance(arr, list) and arr:
            first = arr[0]
            runs_summary = {
                "count": runs_res.get("total") or len(arr),
                "latest_week": first.get("week_start") or first.get("week"),
            }

    snapshot = {
        "source": "GenRank.com API v2",
        "source_site": "https://www.genrank.com",
        "license_note": "데이터 출처: GenRank.com. 각 브랜드의 원본 페이지 링크를 함께 제공합니다.",
        "language": LANG,
        "api_base": BASE_URL,
        "endpoints_used": sorted({c["path"] for c in API_CALLS}),
        "api_call_count": len(API_CALLS),
        "fetched_at": now.isoformat(timespec="seconds"),
        "week_start": week_start,
        "previous_week": previous_week,
        "methodology_version": methodology,
        "measured_at": measured_at,
        "runs_summary": runs_summary,
        "category_keys": SELECTED_KEYS,
        "categories": out_categories,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=1)
    print("저장:", OUT_PATH)
    print("카테고리:", len(out_categories), "| 측정 주:", week_start, "| 방법론:", methodology, "| API 호출:", len(API_CALLS))
    print("엔드포인트:", snapshot["endpoints_used"])


if __name__ == "__main__":
    main()
