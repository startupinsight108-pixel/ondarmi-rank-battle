#!/usr/bin/env python3
"""v3.2 과정 규칙표 — assets/js/planner.js 의 COURSE_TABLE · MODES · CAT_NOTE 와 같은 값.

정적 HTML(index.html)에 「서울 기준 기본 추천 코스」를 JavaScript 없이도 완성된 상태로
박아 넣기 위해 build_pages.py 가 이 표를 읽는다. JS 런타임의 규칙표와 값이 같아야 하며,
Playwright 검증(tests/verify_playwright_v3.py)이 JS COURSE_TABLE 과 전 칸을 대조한다.
"""

MODES = {
    "freeze": {"name": "한파", "tag": "영하 실내 코스", "cls": "m-freeze"},
    "precip": {"name": "비·눈", "tag": "실내 코스", "cls": "m-precip"},
    "heat": {"name": "무더위", "tag": "냉방 실내 코스", "cls": "m-heat"},
    "mild": {"name": "쾌적 야외", "tag": "산책·테라스 코스", "cls": "m-mild"},
}

# 날씨 모드에서 1단계로 쓰는 업종이 실외(산책형)인지 — 「실내 ↔ 실외 뒤집기」 설명용
OUTDOOR_CATS = {"animals-dogs", "animals-plants"}

MODE_RULE = {
    "precip": "강수확률 50%↑ 또는 비·눈 날씨 코드 → 우산 없이 이어지는 실내 3단계",
    "freeze": "기온 0°C↓ → 영하 바람을 피해 따뜻한 실내 3단계",
    "heat": "기온 28°C↑ → 냉방 좋은 실내·저녁 시간 3단계",
    "mild": "기온 1~27°C → 산책·테라스가 가능한 야외 우선 3단계",
}

MODE_REASON = {
    "precip": "비·눈(강수확률 50%↑) 모드라 우산 없이 이어지는 실내 동선",
    "freeze": "영하(0°C↓) 한파 모드라 따뜻한 실내에서 이어지는 동선",
    "heat": "무더위(28°C↑) 모드라 냉방 좋은 실내와 저녁 시간 중심",
    "mild": "쾌적 야외(1~27°C) 모드라 산책·테라스가 가능한 야외 동선",
}

# 날씨 모드 4 × 동행 3 × 일정 3 = 36칸 (실제 20개 업종 key만 사용)
COURSE_TABLE = {
    "precip": {
        "solo": {
            "evening": ["products-food-coffee", "services-restaurant-brands", "content-tv-kdramas"],
            "halfday": ["places-cafes", "places-study-cafes", "services-restaurant-brands"],
            "fullday": ["places-cafes", "services-restaurant-brands", "content-tv-anime"],
        },
        "duo": {
            "evening": ["places-cafes", "services-restaurant-brands", "content-tv-kdramas"],
            "halfday": ["places-cafes", "activities-social", "services-restaurant-brands"],
            "fullday": ["products-food-coffee", "activities-social", "services-restaurant-brands"],
        },
        "family": {
            "evening": ["services-food", "content-tv-kdramas", "products-health-massage"],
            "halfday": ["places-cafes", "services-restaurant-brands", "products-health-massage"],
            "fullday": ["places-cafes", "services-restaurant-brands", "content-tv-anime"],
        },
    },
    "freeze": {
        "solo": {
            "evening": ["products-food-coffee", "services-food", "content-tv-kdramas"],
            "halfday": ["places-study-cafes", "places-cafes", "services-restaurant-brands"],
            "fullday": ["places-study-cafes", "services-restaurant-brands", "places-cafes"],
        },
        "duo": {
            "evening": ["places-cafes", "services-restaurant-brands", "content-tv-kdramas"],
            "halfday": ["places-cafes", "activities-social", "services-restaurant-brands"],
            "fullday": ["places-cafes", "services-restaurant-brands", "activities-social"],
        },
        "family": {
            "evening": ["services-food", "content-tv-kdramas", "products-health-massage"],
            "halfday": ["places-cafes", "services-restaurant-brands", "products-health-massage"],
            "fullday": ["places-cafes", "services-restaurant-brands", "content-tv-anime"],
        },
    },
    "heat": {
        "solo": {
            "evening": ["products-food-coffee", "services-restaurant-brands", "content-gaming-mobile"],
            "halfday": ["places-cafes", "places-study-cafes", "services-restaurant-brands"],
            "fullday": ["places-cafes", "services-restaurant-brands", "content-tv-kdramas"],
        },
        "duo": {
            "evening": ["products-food-coffee", "services-restaurant-brands", "activities-social"],
            "halfday": ["places-cafes", "services-restaurant-brands", "content-tv-kdramas"],
            "fullday": ["places-cafes", "activities-social", "services-restaurant-brands"],
        },
        "family": {
            "evening": ["services-food", "content-tv-kdramas", "products-health-massage"],
            "halfday": ["places-cafes", "services-restaurant-brands", "products-health-massage"],
            "fullday": ["places-cafes", "services-restaurant-brands", "content-tv-anime"],
        },
    },
    "mild": {
        "solo": {
            "evening": ["places-cafes", "services-restaurant-brands", "activities-social"],
            "halfday": ["animals-plants", "places-cafes", "services-restaurant-brands"],
            "fullday": ["animals-plants", "places-cafes", "services-restaurant-brands"],
        },
        "duo": {
            "evening": ["places-cafes", "services-restaurant-brands", "activities-social"],
            "halfday": ["animals-plants", "places-cafes", "activities-social"],
            "fullday": ["animals-plants", "services-restaurant-brands", "activities-social"],
        },
        "family": {
            "evening": ["animals-dogs", "services-restaurant-brands", "places-cafes"],
            "halfday": ["animals-dogs", "places-cafes", "activities-social"],
            "fullday": ["animals-dogs", "places-cafes", "services-restaurant-brands"],
        },
    },
}

# 정적 HTML 기본 코스(서울 기준 기본 시나리오)가 쓰는 칸 — 영하/강수 대비 실내(한파) × 밤 × 연인·친구
DEFAULT_MODE = "freeze"
DEFAULT_SLOT = "evening"
DEFAULT_COMP = "duo"
DEFAULT_CITY = "서울"
DEFAULT_BADGE = "서울 기준 기본 시나리오 · 영하/강수 대비 실내 추천 코스"

SLOTS = {
    "evening": {"name": "밤", "sub": "18:30", "startH": 18, "startM": 30, "hours": 3},
    "halfday": {"name": "반나절", "sub": "13:00", "startH": 13, "startM": 0, "hours": 5},
    "fullday": {"name": "하루 종일", "sub": "10:00", "startH": 10, "startM": 0, "hours": 9},
}
COMPS = {"solo": "혼자", "duo": "연인·친구", "family": "가족·반려동물"}

ROLE_BY_SLOT = {
    "evening": ["시작 — 저녁 전 한 잔·온기", "메인 — 저녁 한 끼", "마무리 — 밤"],
    "halfday": ["시작 — 오후 첫 코스", "메인 — 가운데 코스", "마무리 — 저녁 전"],
    "fullday": ["시작 — 오전", "메인 — 점심·낮", "마무리 — 오후"],
}

CAT_NOTE = {
    "places-cafes": "커피·빵과 함께 앉아 있기 좋은 카페·베이커리",
    "products-food-coffee": "한 잔의 온기를 채우는 커피",
    "services-restaurant-brands": "실내에서 든든하게 먹는 외식 한 끼",
    "services-retail-convenience": "지나가며 간식·음료를 챙기는 편의점",
    "services-food": "집에서 바로 받아 먹는 배달·밀키트",
    "software-ecommerce-shopping": "집에서 편하게 둘러보는 쇼핑 앱",
    "software-ecommerce-secondhand": "안 쓰는 물건을 정리하는 중고거래 앱",
    "content-tv-kdramas": "집에서 몰아보는 K-드라마 홈시네마",
    "content-music-kpop": "기분을 띄우는 K-Pop 플레이리스트",
    "content-tv-anime": "가족과 함께 보기 좋은 애니메이션 홈시네마",
    "content-gaming-mobile": "한 판 가볍게 즐기는 모바일 게임",
    "software-ai": "코스 정리에도 쓸 수 있는 AI 도구",
    "software-os-browsers": "집에서 쓰기 편한 웹 브라우저",
    "animals-dogs": "야외 산책의 동반자 — 인기 견종",
    "animals-cats": "집에서 함께 쉬는 고양이",
    "animals-plants": "산책길에 들르기 좋은 식물·가드닝",
    "places-study-cafes": "조용히 앉아 공부·작업하는 스터디카페",
    "places-travel-countries": "다음 여행지를 떠올리는 여행지",
    "activities-social": "보드게임 카페·방탈출·노래방 같은 놀이 활동",
    "products-health-massage": "하루 끝을 풀어 주는 마사지·리커버리 기기",
}

# 지도 길찾기 링크를 붙이는 오프라인·장소형 업종 (planner.js PLACE_CATS 와 동일)
PLACE_CATS = {
    "places-cafes",
    "products-food-coffee",
    "services-restaurant-brands",
    "services-retail-convenience",
    "places-study-cafes",
    "activities-social",
}


def all_used_cats() -> set:
    used = set()
    for mode in COURSE_TABLE.values():
        for comp in mode.values():
            for cell in comp.values():
                used.update(cell)
    return used


def flip_pairs() -> list:
    """같은 (동행·일정) 칸에서 한파(실내)와 쾌적 야외(야외) 1단계가 서로 뒤집히는 칸 목록."""
    out = []
    for comp in COURSE_TABLE["freeze"]:
        for slot in COURSE_TABLE["freeze"][comp]:
            a = COURSE_TABLE["freeze"][comp][slot]
            b = COURSE_TABLE["mild"][comp][slot]
            if a != b:
                out.append((comp, slot, a, b))
    return out
