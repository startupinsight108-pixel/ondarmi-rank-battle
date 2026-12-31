# 온닮이 랭크 대전 (Ondarmi Rank Battle)

**AI 6곳의 왕좌를 걸고 펼쳐지는 5라운드 브랜드 승부** — GenRank.com의 주간 AI 추천 랭킹을 카드 배틀 게임으로 바꾼 웹 게임입니다.
화면에 나오는 모든 브랜드 카드·점수·순위·격차는 **GenRank.com API v2의 실제 응답**으로만 만들며, 카드의 점수가 곧 전투력이자 데미지가 됩니다.

- 제작: **존킴(Johnkim)**
- 출품: **GenRank.com 개발·영상 공모전 2027 — 개발 트랙**
- 배포(GitHub Pages): `https://startupinsight108-pixel.github.io/ondarmi-rank-battle/` *(저장소 `main` 브랜치 루트를 그대로 정적 서빙 — canonical·og:url·sitemap·robots 모두 이 주소 기준)*
- 저장소: `https://github.com/startupinsight108-pixel/ondarmi-rank-battle`
- 데이터: **출처: GenRank.com** · 측정 주 **2026-12-27** (이전 주 2026-12-20) · 방법론 v7.3 · 수집 2026-12-31

![첫 화면](docs/screenshots/01_title.jpg)

## 무엇을 하는 게임인가

| | 내용 |
| --- | --- |
| 카테고리 | 20개 (전체 657개 중 게임용 선정) · 카테고리당 상위 15개 = **브랜드 카드 300장** |
| 모드 1 · 5라운드 대장전 | 체력 100으로 시작해 무작위 5개 카테고리에서 카드 대결. 매 라운드 전술(「기세 몰기」/「방어 예측」)을 고르고, 공개된 3장 중 1장을 골라 라이벌의 비공개 카드와 실제 점수로 충돌 → 점수 차가 데미지 |
| 모드 2 · 도전! 카테고리 선택전 | 카테고리를 고르면 상위 15개 중 두 브랜드가 나옴 → AI 6곳 종합 점수가 더 높은 쪽을 5문제 동안 맞히기 (하트 3개) |
| 근거 표시 | 모든 대결 결과에 양쪽 브랜드의 실제 점수·순위·격차, "왜 이겼는지/졌는지", GenRank.com 카테고리·브랜드 원문 링크, 측정 주 표시 |
| 등급 | 108성 호걸 등급 6단계 (천강성·급시우 ~ 지살성·금모호) · 결과 공유 문구 복사 · 다시 도전 |

### 5라운드 대장전 규칙

1. 매 라운드 실제 카테고리 하나가 열리고, 상위 15장 중 4장을 뽑아 플레이어에게 3장 공개·라이벌에게 1장 비공개 배정 (1~4위 1장, 5~8위 1장, 9~15위 2장 보장).
2. **전술 선택** — 「기세 몰기」: 이기면 데미지 ×1.5, 지면 피해 ×1.25 / 「방어 예측」: 이기면 데미지 ×0.8, 지면 피해 ×0.5, 져도 연승 유지.
3. 공개된 3장 중 1장을 고르면 라이벌 카드와 동시 공개, 실제 `score` 비교.
4. **데미지** = `6 + 34 × (승자 점수 − 패자 점수) ÷ 4장 중 최고점` (6~40) × 크리티컬(승자 점수 ≥ 패자 점수 × 2 → ×1.5) × 연승 콤보(2연승부터 +10%, 최대 +30%) × 전술 배율 (최종 상한 60).
5. 5라운드 종료 시 체력이 높은 쪽 승리, 어느 한쪽 체력 0이면 즉시 KO. 체력 동점이면 크리티컬→최고 연승 순, 그래도 같으면 무승부.

![배틀](docs/screenshots/02_battle.jpg)
![라운드 결과](docs/screenshots/03_reveal.jpg)
![최종 결과](docs/screenshots/04_result.jpg)

## 핵심 기능

- **실데이터 카드 배틀**: 카드·점수·순위·데미지가 전부 `data/genrank_snapshot.json`(GenRank.com API v2 실응답)에서 계산됩니다. 코드에 박아 둔 점수나 예시 데이터는 없습니다.
- **정적 생성 + 검색 노출**: `scripts/build_pages.py`가 `index.html`, `cat/{key}/index.html`(20개), `brand/{id}/index.html`(292개), `sitemap.xml`(313 URL), `robots.txt`를 만듭니다. JS 없이도 카테고리·브랜드·실제 점수가 첫 HTML에 들어 있습니다.
- **GenRank.com 연결**: 카드·결과 패널·정적 페이지마다 해당 GenRank.com 카테고리/브랜드 원문으로 새 창 링크(`target="_blank" rel="noopener"`), 데이터 옆에 측정 주 표기.
- **오류 처리**: 스냅샷 `fetch` 실패·JSON 오류·빈 데이터 시 친절한 오류 화면 + "다시 시도" 버튼.
- **주간 자동 갱신**: `.github/workflows/refresh-genrank.yml` — 매주 월요일 09:00 KST(00:00 UTC)에 API 재수집 → 정적 페이지 재빌드 → 커밋. (워크플로 템플릿은 `docs/github-workflows/refresh-genrank.yml`에 있으며, 아래 "데이터 갱신 방법"의 한 줄로 저장소에 추가합니다.)
- **모바일 대응**: 1280×720과 390×844에서 실제 클릭으로 5라운드 완주 검증.

![카테고리 페이지](docs/screenshots/06_category.jpg)

## 사용한 GenRank.com API v2 경로

Base URL: `https://www.genrank.com/api/v2` · 인증: `Authorization: Bearer $GENRANK_API_KEY` · 언어: `language=ko`
실제 호출은 **3개 경로, 총 22회**입니다 (일일 한도 1,000건 중 22건).

| 메서드 · 경로 | 호출 수 | 쓰임 |
| --- | ---: | --- |
| `GET /categories?language=ko&limit=1000` | 1 | 전체 657개 카테고리 목록 → 게임용 20개 선정 |
| `GET /runs?language=ko` | 1 | 주간 측정 회차 확인 (최신 2026-12-27) |
| `GET /categories/{key}/rankings?language=ko` | 20 | 카테고리별 랭킹(상위 50위 응답) → 상위 15위를 카드로 저장 |

게임에 넣은 카테고리 key 20개:
`places-cafes` · `products-food-coffee` · `services-restaurant-brands` · `services-retail-convenience` · `services-food` · `software-ecommerce-shopping` · `software-ecommerce-secondhand` · `content-tv-kdramas` · `content-music-kpop` · `content-tv-anime` · `content-gaming-mobile` · `software-ai` · `software-os-browsers` · `animals-dogs` · `animals-cats` · `animals-plants` · `places-study-cafes` · `places-travel-countries` · `activities-social` · `products-health-massage`

스냅샷 필드: `source`, `endpoints_used`, `api_call_count`, `fetched_at`, `week_start`, `previous_week`, `methodology_version`, `categories[{key, name_ko, name_en, level, total, questions, url, rankings[{id, slug, name, rank, score, previous_rank, url}]}]`.

## 데이터 갱신 방법

```bash
export GENRANK_API_KEY="..."          # 환경 변수로만 전달 (파일·저장소에 기록 금지)
python3 scripts/fetch_genrank.py      # data/genrank_snapshot.json 갱신 (22콜)
python3 scripts/build_pages.py        # index.html · cat/* · brand/* · sitemap.xml · robots.txt 재생성
python3 scripts/make_og.py            # (선택) assets/og/og-cover.png 재생성
```

GitHub Actions로 자동 갱신하려면: ① GitHub 웹에서 `Add file → Create new file`로 경로 `.github/workflows/refresh-genrank.yml`을 만들고 `docs/github-workflows/refresh-genrank.yml` 내용을 그대로 붙여 커밋 → ② 저장소 `Settings → Secrets and variables → Actions`에 `GENRANK_API_KEY` 등록 → ③ Actions 탭에서 `Refresh GenRank data`를 한 번 실행해 확인합니다. 이후 매주 월요일 09:00 KST에 자동 실행됩니다. *(연결된 GitHub App 토큰에 `workflows` 권한이 없어 워크플로 파일은 템플릿으로 두었습니다.)*

## 로컬 실행

정적 사이트입니다. 저장소 루트에서 간단히 서버를 띄워 엽니다.

```bash
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000/index.html
# 딥링크 예: http://localhost:8000/index.html?cat=places-cafes&mode=duel
```

### 검증 (Playwright)

```bash
python3 tests/verify_playwright.py    # 데스크톱 1280×720 · 모바일 390×844 · 오류 화면까지 117개 검사
# 결과: verify/report.json, verify/rb_*.png
```

## 디렉터리 구조

```
index.html                 게임 본체 + JS 없이도 읽히는 정적 랭킹 미리보기 (빌드 산출물)
cat/{key}/index.html       카테고리별 정적 랭킹 페이지 20개 (빌드 산출물)
brand/{id}/index.html      브랜드별 정적 페이지 292개 (빌드 산출물)
data/genrank_snapshot.json GenRank.com API v2 수집 스냅샷 (측정 주 2026-12-27)
assets/css/game.css        한지·먹빛·주홍·금박 스타일
assets/js/game.js          게임 로직 (5라운드 대장전 · 카테고리 선택전)
assets/chars/*.webp        온닮이 캐릭터 6장 (자체 자산 · MIT 제외)
assets/og/og-cover.png     1200×630 공유 이미지
scripts/fetch_genrank.py   API 수집 스크립트
scripts/build_pages.py     정적 HTML·sitemap·robots·_headers 빌드
scripts/make_og.py         OG 이미지 생성
docs/PROPOSAL.md           출품 기획서 (PDF는 별도)
docs/screenshots/          README·기획서용 스크린샷
tests/verify_playwright.py 실제 클릭 검증 스크립트
docs/github-workflows/refresh-genrank.yml  주간 자동 갱신 워크플로 템플릿
```

## AI 도구 활용 범위 (솔직 명시)

- **기획·코드·디자인 보조**: AI 어시스턴트가 기획 정리, 프론트엔드 코드, 빌드 스크립트, 문서 편집을 도왔고, 제작자 존킴(Johnkim)이 확인·책임집니다.
- **데이터**: 화면의 브랜드명·점수·순위·질문 수·카테고리 주소는 **GenRank.com API v2의 실제 응답만** 사용했습니다. 지어낸 수치·예시 데이터·고정 점수는 없습니다.
- **캐릭터 이미지**: 생성형 AI로 새로 만든 그림이 아니라 온기닮다가 보유한 기존 온닮이 수호전 캐릭터 자산 6장입니다.
- **API 키**: 환경 변수·GitHub Secrets에만 저장하며 저장소·화면·문서 어디에도 값을 남기지 않습니다.

## 데이터 출처와 공정성

- **출처: GenRank.com** — 모든 페이지 하단·상단과 각 결과 패널에 표기합니다.
- GenRank.com 점수는 AI 서비스 6곳(ChatGPT · 네이버 AI 브리핑 · 네이버 AI탭 · Claude · Gemini · 구글 AI 개요)의 답변에 브랜드가 언급된 정도를 정리한 **AI 추천 순위**입니다. 품질 순위나 판매 순위가 아니며, 게임은 "AI 6곳이 이 브랜드를 얼마나 앞세웠는가"로만 표현합니다.
- 측정 주: **2026-12-27** (이전 주 2026-12-20) · 방법론 v7.3 · 데이터 기준일 2026-12-31.

## 라이선스

코드와 문서는 **MIT License** ([LICENSE](LICENSE))입니다. 단, `assets/chars/*.webp` 캐릭터 자산은 온기닮다 소유로 MIT 라이선스에서 제외됩니다. GenRank.com 데이터의 권리는 GenRank.com에 있습니다.
