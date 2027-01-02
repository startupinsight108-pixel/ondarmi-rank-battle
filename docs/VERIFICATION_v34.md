# 온닮이 랭크 대전 v3.4 — 검증 실측 요약 (Verification)

> v3.3 AI 예선 심사(49.4 / 80)에서 **"코드 증거 없음/부족"**으로 감점한 4개 항목의 증거를 실측으로 정리한 문서입니다.
> 실행: `python3 tests/verify_playwright_v3.py` · `python3 tests/verify_resilience_v34.py` · `python3 scripts/check_snapshot.py`
> 결과 파일: `verify/report_v3.json` · `verify/report_v34_resilience.json` · 스크린샷 `verify/v34_*.png`

## 0. 실행 요약 (2027-01-02, 로컬 Playwright · Chromium)

| 스크립트 | 검사 수 | 실패 | 비고 |
| --- | ---: | ---: | --- |
| `tests/verify_playwright_v3.py` (회귀 전체) | 240 | 0 | 데스크톱 1280×720 · 모바일 390×844 · JS 꺼짐(1,280) 정적 · 콘솔 error 0 · pageerror 0 · 4xx/5xx 0 · 가로 스크롤 0 |
| `tests/verify_resilience_v34.py` (오류 시뮬레이션) | 87 | 0 | 오프라인(route.abort·context offline) · HTTP 500 · 빈 결과(`{}`) · JSON 오류 · 4초 느림 · 8초 타임아웃 · 스냅샷 로드 실패 · localStorage 차단 · WFI 1클릭 동작 |
| `scripts/check_snapshot.py` (스냅샷 무결) | — | 0 | 업종 20 · 카드 300 · 고유 브랜드 292 · rank 1~15 연속 · 모든 원문 URL `https://www.genrank.com/ko-kr/…` · 비밀 패턴 0건 |

## 1. 날씨-순위 판도 역전 지수 (Weather-Flip Index) — 스냅샷 실계산

- 측정 주 2026-12-27 · 방법론 v7.3 스냅샷에서 `scripts/build_pages.py wfi_stats()`와 `assets/js/planner.js wfiStats()`가 **같은 규칙**으로 계산(정적 HTML과 JS 갱신 문구 일치 — Playwright 대조 통과).
- 동행×일정 9칸(혼자·연인·친구·가족 × 밤·반나절·하루 종일)에서 **한파(0°C↓) → 쾌적 야외(1~27°C)** 전환 시:
  - **1단계 AI 추천 1위 브랜드가 뒤집히는 칸 8/9 (88.9%)** — 1단계 업종이 달라지는 칸(=1위 브랜드가 달라지는 칸) 8칸.
  - **실내→야외로 뒤집히는 칸 7칸** (1단계가 식물 및 가드닝 또는 강아지).
  - **뒤집힌 뒤 1위 격차율 평균 −11.5%p** — 7칸 좁아짐 · 1칸 넓어짐 · 1칸 그대로(±0.0%p 이내).
  - **비·눈 ↔ 한파에서 1단계가 다른 칸 3/9**.
- 대표 칸(연인·친구 × 반나절): **카페 및 베이커리 컴포즈커피 196.17점**(2위 투썸 169.81점과 26.36점/13.4% 차 · 경합) → **식물 및 가드닝 산세베리아 165.23점**(2위 금전수 147.81점과 17.42점/10.5% 차 · 경합) — 카드마다 **GenRank.com 브랜드 원문 + 업종 원문 링크(주소 문자열까지 표시)**.
- 1클릭 동작 실측(`run_wfi_interactive`): `[한파][비·눈][무더위][쾌적 야외]` 전환마다 `#wfiAfter data-cat`이 코스 규칙표와 일치 · 근거 문구(1위 격차율 전후) 갱신 · 공유 카드 `canvas.toDataURL('image/png')` 길이 > 20,000 · `.ics` 다운로드(파일명 `ondarmi-wfi-*.ics`) · ☆ 즐겨찾기 localStorage(`ondarmi-rank-battle:v3:wfi-favs`) 저장·칩 표시.

## 2. 오류 대응 코드 지도 — 시뮬레이션 실측 (verify_resilience_v34 · 87검사)

| 상태 | 강제 방법 | 실측 결과 |
| --- | --- | --- |
| 네트워크 실패 | `route.abort()` (api.open-meteo.com) | `weatherStatus=error` · `날씨를 불러오지 못했어요 (네트워크 오류).` · `#wxFallback[data-kind=network]` · 기온 직접 선택 + `[날씨 다시 시도]` · 정적 기본 코스·WFI 유지 → 재시도로 `data-source=live` 복구 |
| 오프라인 | `context.set_offline(True)` 후 재요청 | `weatherStatus=offline` (`navigator.onLine===false` 분기) · `오프라인 상태예요. 연결이 돌아오면 자동으로 다시 시도할게요.` · `data-kind=offline` · `online` 이벤트 자동 재시도 코드 + `[다시 시도]`로 복구 |
| HTTP 오류 | `route.fulfill(status=500)` | `weatherStatus=error` · `날씨를 불러오지 못했어요 (HTTP 500).` · `data-kind=http` · 정적 기본 코스 3단계 그대로 |
| 빈 결과 | `route.fulfill(200, "{}")` | `weatherStatus=empty` · `날씨 데이터가 비어 있어요(빈 결과).` · `data-kind=empty` · 기온 −3°C 직접 선택 → 한파 모드 전환·코스 생성 가능 |
| JSON 오류 | `route.fulfill(200, "<html>…")` | `weatherStatus=error` · `날씨 응답을 해석하지 못했어요(JSON 오류).` · `data-kind=json` |
| 느린 응답 | 4.8초 지연 응답 | `오늘 날씨를 불러오고 있어요…` → 4초 뒤 `날씨 응답이 조금 느려요…` → 정상 복구(`data-source=live`) |
| 8초 타임아웃 | 무응답 route | 8초 안팎(7~11.8초)에 `weatherStatus=timeout` · `날씨 응답이 8초를 넘어 요청을 멈췄어요.` · `data-kind=timeout` · `[다시 시도]` 복구 |
| 스냅샷 로드 실패 | `data/*.json`을 500으로 | `측정 데이터를 불러오지 못했어요` 오류 화면 + `[다시 시도]` + `#rankings` 정적 판도 20개 업종 그대로 → 재시도로 앱 복구 |
| localStorage 차단 | `localStorage` getter throw | 페이지 로드 · pageerror 0 · WFI 즐겨찾기 안내 표시 · ☆ 클릭해도 오류 없음 · 코스 보관함 안내 표시 |

정적 HTML(`index.html`)에도 같은 내용이 `#resilience` 오류 대응 코드 지도로 들어 있고(상태별 화면 문구·폴백·파일·함수), `README.md`의 「오류 처리 코드 지도」 표와 동일합니다. 코드 위치: `assets/js/planner.js` `classifyWeatherError()` · `weatherStateHtml()` · `fetchWeather()`(4초 `WEATHER_SLOW_MS` · 8초 `WEATHER_TIMEOUT_MS` · `AbortController`) · `window.addEventListener('online', …)` · `assets/js/game.js` `init()` · `setLoading()` · `showError()`.

## 3. GenRank.com 원문 링크 증거 (첫 화면 정적 HTML)

- 첫 HTML(JavaScript 없이)에 존재하는 GenRank.com 원문 링크: 기본 코스 3단계(브랜드 3 + 업종 3+) · **WFI 전후 카드 4개(브랜드 2 + 업종 2)** · 시그널 보드·매트릭스 업종 링크 18개 · 이변 TOP 10행(브랜드+업종) · 판도 지도 20행 · 업종 인사이트 20행 · FAQ — Playwright 계수 검사 통과.
- WFI 카드는 링크 텍스트에 원문 주소를 그대로 표시: `www.genrank.com/ko-kr/e/컴포즈커피 ↗` · `www.genrank.com/ko-kr/c/places-cafes ↗` — HTML 소스만 읽어도 원문 위치를 확인할 수 있습니다.
- `scripts/check_snapshot.py`: `OK categories=20 cards=300 unique_brands=292` · 모든 원문 URL 형식 검사 · 비밀 값 패턴 4종 0건(API 키 접두어 포함) — **API 키 없이 동작**하는 실제 검증 스크립트(데이터 갱신 전후에 실행).

## 4. 디자인·모바일 실측

- 모바일 390×844: 가로 스크롤 0(`scrollWidth === 390`) · 첫 뷰포트에 날씨 카드 + 지역 9칩(2줄 wrap, 잘림 0) + 날짜/일정/동행 칩 + `30초 코스 만들기` 버튼 · 터치 44px↑ · WFI는 칩·버튼 바로 아래에서 시작(모드 버튼 44px).
- 데스크톱 1280×720: 첫 뷰포트에 h1 · 타깃 문장 · 시그널 스트립 · **WFI 시뮬레이터(8/9 · 모드 버튼 4종 · 전후 카드)** 시작 · 날씨 카드·칩·버튼.
- 커밋된 증거 스크린샷: `docs/screenshots/v34_home_1280.jpg` · `v34_wfi_1280.jpg` · `v34_home_mobile_390.jpg` (+ `verify/v34_*.png` 원본 9장).

## 5. 보존 회귀 (v3.0~v3.3 기능 100%)

Open-Meteo 실호출 대조(기온 1.5°C 이내·모드 판정 일치) · 36칸 규칙표 전수 · `.ics` 내용 · 1080×1080 공유 카드 PNG · 코스 문구 복사(clipboard+fallback) · 코스 보관함·북마크·스탬프(localStorage) · 빈 검색 초기화 · Geolocation 거부/허용 · 정적 313페이지(cat 20 · brand 292) · sitemap 313 URL · robots.txt · 배지 대비(contest 9.06:1 · tight 7.96:1 · dominant 5.84:1) · FAQPage JSON-LD — 전부 통과.
