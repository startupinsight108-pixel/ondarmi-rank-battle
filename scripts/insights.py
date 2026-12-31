#!/usr/bin/env python3
"""GenRank.com 스냅샷(실응답)에서 v2.0 '판도 인사이트'를 자동 계산한다.

새 수치를 지어내지 않는다. 모든 값은 data/genrank_snapshot.json 의
score · rank · previous_rank 에서만 나온다.

계산 규칙 (화면·README·insights.json 에 같은 문구로 표기)
  1) 1·2위 격차          gap12     = score(1위) - score(2위)
     격차율              gap_pct   = gap12 / score(1위) * 100
  2) 상위 3개 점유율     top3_share = (score 1위+2위+3위) / (상위 15개 score 합) * 100
  3) 판정(regime)        gap_pct >= 20  또는 top3_share >= 50  → 독주
                         gap_pct < 5  이고 top3_share < 40     → 혼전
                         그 밖                              → 경합
  4) 주간 변동           delta     = previous_rank - rank  (양수 = 상승)
                         previous_rank 가 없으면 '신규(지난주 순위 없음)'
  5) 추격 난이도         gap_to_above = score(바로 위 순위) - score(해당)
                         pct_of_leader = score(해당) / score(1위) * 100

실행:
    python3 scripts/insights.py          # data/insights.json 만 생성
"""
from __future__ import annotations

import json
import os
from decimal import Decimal, ROUND_HALF_UP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAP_PATH = os.path.join(ROOT, "data", "genrank_snapshot.json")
OUT_PATH = os.path.join(ROOT, "data", "insights.json")

# 판정 임계값 (문서·화면에 그대로 노출)
GAP_DOMINANT = 20.0   # %
TOP3_DOMINANT = 50.0  # %
GAP_CLOSE = 5.0       # %
TOP3_CLOSE = 40.0     # %

RULE_TEXT = (
    "1·2위 격차 = 1위 점수 − 2위 점수, 격차율 = 격차 ÷ 1위 점수 × 100 · "
    "상위 3개 점유율 = 상위 3개 점수 합 ÷ 상위 15개 점수 합 × 100 · "
    "판정 = 격차율 20% 이상 또는 점유율 50% 이상 '독주', 격차율 5% 미만이면서 점유율 40% 미만 '혼전', 그 밖은 '경합' · "
    "주간 변동 = 지난주 순위 − 이번 주 순위(양수면 상승) · "
    "추격 격차 = 바로 위 순위 점수 − 해당 브랜드 점수, 1위 대비 비율 = 해당 점수 ÷ 1위 점수 × 100"
)


def r2(x) -> float:
    d = Decimal(str(float(x))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(d)


def r1(x) -> float:
    d = Decimal(str(float(x))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return float(d)


def f2(x) -> str:
    return f"{Decimal(str(float(x))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,.2f}"


def classify(gap_pct: float, top3_share: float) -> tuple[str, str]:
    if gap_pct >= GAP_DOMINANT or top3_share >= TOP3_DOMINANT:
        return "독주", "dominant"
    if gap_pct < GAP_CLOSE and top3_share < TOP3_CLOSE:
        return "혼전", "tight"
    return "경합", "contest"


def compute(snap: dict) -> dict:
    cats_out = []
    up_all = []
    down_all = []
    new_all = []
    counts = {"독주": 0, "경합": 0, "혼전": 0}
    total_up = total_down = total_same = total_new = 0

    for c in snap["categories"]:
        rankings = [r for r in c.get("rankings", []) if r.get("score") is not None]
        top1, top2 = rankings[0], rankings[1]
        top3 = rankings[:3]
        score_sum = sum(r["score"] for r in rankings)
        top3_sum = sum(r["score"] for r in top3)
        gap12 = r2(top1["score"] - top2["score"])
        gap_pct = r1(gap12 / top1["score"] * 100) if top1["score"] else 0.0
        top3_share = r1(top3_sum / score_sum * 100) if score_sum else 0.0
        regime, regime_code = classify(gap_pct, top3_share)
        counts[regime] += 1

        prev_available = any(r.get("previous_rank") is not None for r in rankings)

        chase = []
        for i, r in enumerate(rankings):
            if i == 0:
                continue
            above = rankings[i - 1]
            chase.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "rank": r["rank"],
                    "score": r2(r["score"]),
                    "gap_to_above": r2(above["score"] - r["score"]),
                    "above_name": above["name"],
                    "pct_of_leader": r1(r["score"] / top1["score"] * 100),
                }
            )

        moves = []
        cat_up = cat_down = cat_new = cat_same = 0
        for r in rankings:
            prev = r.get("previous_rank")
            if prev is None:
                if prev_available:
                    cat_new += 1
                    total_new += 1
                    new_all.append(
                        {
                            "id": r["id"],
                            "name": r["name"],
                            "cat_key": c["key"],
                            "cat_name": c["name_ko"],
                            "rank": r["rank"],
                            "previous_rank": None,
                            "delta": None,
                            "score": r2(r["score"]),
                            "url": r["url"],
                            "cat_url": c["url"],
                        }
                    )
                continue
            delta = int(prev) - int(r["rank"])
            if delta == 0:
                cat_same += 1
                total_same += 1
                continue
            mv = {
                "id": r["id"],
                "name": r["name"],
                "cat_key": c["key"],
                "cat_name": c["name_ko"],
                "rank": r["rank"],
                "previous_rank": int(prev),
                "delta": delta,
                "score": r2(r["score"]),
                "url": r["url"],
                "cat_url": c["url"],
            }
            moves.append(mv)
            if delta > 0:
                cat_up += 1
                total_up += 1
                up_all.append(mv)
            else:
                cat_down += 1
                total_down += 1
                down_all.append(mv)
        moves.sort(key=lambda m: (-m["delta"], m["rank"]))
        cat_movers_up = sorted([m for m in moves if m["delta"] > 0], key=lambda m: (-m["delta"], m["rank"]))[:3]
        cat_movers_down = sorted([m for m in moves if m["delta"] < 0], key=lambda m: (m["delta"], m["rank"]))[:3]

        if not prev_available:
            move_note = "이 업종은 지난주 순위가 없어(이번 주 처음 측정) 주간 변동을 계산할 수 없습니다."
        elif not moves:
            move_note = "상위 15개 브랜드 모두 지난주와 순위가 같습니다."
        else:
            move_note = f"상승 {cat_up}곳 · 하락 {cat_down}곳" + (f" · 신규 진입 {cat_new}곳" if cat_new else "")

        # 자동 생성 인사이트 문장 (실제 수치만 사용)
        insight = (
            f"1위 {top1['name']} {f2(top1['score'])}점, 2위 {top2['name']} {f2(top2['score'])}점 — "
            f"격차 {f2(gap12)}점(1위의 {gap_pct:.1f}%). 상위 3개가 상위 15개 점수 합의 {top3_share:.1f}%를 차지합니다. "
            f"이번 주 판정은 '{regime}'입니다."
        )

        cats_out.append(
            {
                "key": c["key"],
                "name_ko": c["name_ko"],
                "url": c["url"],
                "total": c.get("total"),
                "questions": c.get("questions"),
                "week_start": c.get("week_start") or snap.get("week_start"),
                "previous_week": c.get("previous_week") or snap.get("previous_week"),
                "prev_available": prev_available,
                "top1": {
                    "id": top1["id"],
                    "name": top1["name"],
                    "score": r2(top1["score"]),
                    "url": top1["url"],
                    "rank": top1["rank"],
                    "previous_rank": top1.get("previous_rank"),
                },
                "top2": {
                    "id": top2["id"],
                    "name": top2["name"],
                    "score": r2(top2["score"]),
                    "url": top2["url"],
                    "rank": top2["rank"],
                    "previous_rank": top2.get("previous_rank"),
                },
                "top3_names": [r["name"] for r in top3],
                "gap12": gap12,
                "gap12_pct": gap_pct,
                "top3_share_pct": top3_share,
                "regime": regime,
                "regime_code": regime_code,
                "insight": insight,
                "chase": chase,
                "moves": moves,
                "movers_up": cat_movers_up,
                "movers_down": cat_movers_down,
                "move_note": move_note,
                "counts": {"up": cat_up, "down": cat_down, "same": cat_same, "new": cat_new},
            }
        )

    # 전체 이변 TOP
    up_all.sort(key=lambda m: (-m["delta"], m["rank"]))
    down_all.sort(key=lambda m: (m["delta"], m["rank"]))
    top_up = up_all[:5]
    top_down = down_all[:5]

    # 헤드라인 (실제 수치로만 생성)
    by_gap = sorted(cats_out, key=lambda c: c["gap12_pct"])
    tiniest = by_gap[0]
    widest = by_gap[-1]
    by_share = sorted(cats_out, key=lambda c: -c["top3_share_pct"])
    most_share = by_share[0]
    headlines = [
        f"가장 치열한 1위 경쟁 — {tiniest['name_ko']}: {tiniest['top1']['name']} {f2(tiniest['top1']['score'])}점 vs "
        f"{tiniest['top2']['name']} {f2(tiniest['top2']['score'])}점, 단 {f2(tiniest['gap12'])}점({tiniest['gap12_pct']:.1f}%) 차",
        f"가장 굳건한 1위 — {widest['name_ko']}: {widest['top1']['name']}가 2위 {widest['top2']['name']}를 "
        f"{f2(widest['gap12'])}점({widest['gap12_pct']:.1f}%) 앞섬",
        f"상위 3개 독식 — {most_share['name_ko']}: 상위 3개({' · '.join(most_share['top3_names'])})가 상위 15개 점수의 {most_share['top3_share_pct']:.1f}%",        f"이번 주 최대 상승 — {top_up[0]['name']}({top_up[0]['cat_name']}): 지난주 {top_up[0]['previous_rank']}위 → "
        f"이번 주 {top_up[0]['rank']}위 (▲{top_up[0]['delta']})",
    ]

    overall = {
        "category_count": len(cats_out),
        "brand_count": len({r["id"] for c in snap["categories"] for r in c["rankings"]}),
        "card_count": sum(len(c["rankings"]) for c in snap["categories"]),
        "regime_counts": counts,
        "avg_gap_pct": r1(sum(c["gap12_pct"] for c in cats_out) / len(cats_out)),
        "avg_top3_share_pct": r1(sum(c["top3_share_pct"] for c in cats_out) / len(cats_out)),
        "tiniest": {"key": tiniest["key"], "name": tiniest["name_ko"], "gap12": tiniest["gap12"], "gap12_pct": tiniest["gap12_pct"]},
        "widest": {"key": widest["key"], "name": widest["name_ko"], "gap12": widest["gap12"], "gap12_pct": widest["gap12_pct"]},
        "most_share": {"key": most_share["key"], "name": most_share["name_ko"], "top3_share_pct": most_share["top3_share_pct"]},
        "counts": {"up": total_up, "down": total_down, "same": total_same, "new": total_new},
        "top_up": top_up,
        "top_down": top_down,
        "new_entries": new_all,
        "headlines": headlines,
    }

    return {
        "source": "GenRank.com API v2 실응답에서 자동 계산 (data/genrank_snapshot.json)",
        "week_start": snap.get("week_start"),
        "previous_week": snap.get("previous_week"),
        "methodology_version": snap.get("methodology_version"),
        "rules": RULE_TEXT,
        "thresholds": {
            "gap_dominant": GAP_DOMINANT,
            "top3_dominant": TOP3_DOMINANT,
            "gap_close": GAP_CLOSE,
            "top3_close": TOP3_CLOSE,
        },
        "overall": overall,
        "categories": cats_out,
    }


def main() -> None:
    with open(SNAP_PATH, encoding="utf-8") as f:
        snap = json.load(f)
    ins = compute(snap)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(ins, f, ensure_ascii=False, separators=(",", ":"))
    o = ins["overall"]
    print(f"insights.json: categories={len(ins['categories'])} regimes={o['regime_counts']} moves={o['counts']}")
    for h in o["headlines"]:
        print(" -", h)


if __name__ == "__main__":
    main()
