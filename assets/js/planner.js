/* ==========================================================================
   온닮이 랭크 대전 v3.4 · planner.js — 「날씨가 뒤집는 AI 추천 판도」
   - GenRank 판도 지수(1·2위 격차·독주/경합/혼전 판정·상위 3개 점유율·주간 변동) × Open-Meteo 실시간 날씨
     → 실내·실외 선택을 뒤집는 3단계 코스 의사결정 엔진
   - v3.4: 첫 화면 「날씨-순위 판도 역전 지수 (Weather-Flip Index)」 시뮬레이터 (#wfi)
     · wfiStats() — 동행×일정 9칸에서 한파 ↔ 쾌적 야외 전환 시 1단계 AI 추천 1위가 뒤집히는 칸(8/9)과
       격차율 변화(평균 −11.5%p)를 실스냅샷으로 계산
     · renderWfi() — 1클릭 모드 전환([한파][비·눈][무더위][쾌적 야외]) → 전후 카드·근거 수치 즉시 갱신
     · wfiShareCard()/wfiDownloadIcs()/toggleWfiFav() — 공유 카드 PNG · 캘린더 .ics · 즐겨찾기(localStorage)
   - v3.4 안정성: classifyWeatherError() 가 빈 결과(empty) · 오프라인 · HTTP · JSON · 타임아웃을
     각각 다른 안내 문구로 분류하고, 모두 정적 기본 코스(#defaultCourse)·WFI(#wfi) 유지 + 기온 직접 선택으로 폴백
   - v3.2: index.html 에 정적으로 박힌 「서울 기준 기본 추천 코스」(#defaultCourse)를
     실시간 날씨·선택 조건(지역·날짜·일정·동행)으로 다시 계산해 부드럽게 갱신한다.
     날씨를 못 불러오면(실패·타임아웃) 정적 기본 코스를 그대로 유지한다.
   - 날씨: Open-Meteo (https://api.open-meteo.com/v1/forecast · 무료 · API 키 없음 · CORS 허용)
     · 도시 8곳 + 브라우저 Geolocation(현재 위치)
     · 실제 기온·강수확률·강수량·WMO 날씨 코드로 날씨 모드 4종 판정
       비·눈 / 한파 / 무더위 / 쾌적 야외
     · 4초 넘으면 느린 응답 안내 · 8초 타임아웃(AbortController) · 실패 시 기온 직접 선택 fallback
   - 업종·브랜드·점수·순위·측정 주: data/genrank_snapshot.json (GenRank.com API v2 실응답) 그대로.
     날씨에 맞춰 새 브랜드를 지어내지 않고, 실제 20개 업종의 상위 1~3위 브랜드만 코스에 쓴다.
   - 날씨 모드 4 × 일정 3 × 동행 3 = 36개 규칙표(COURSE_TABLE) → 3단계 실제 코스
   - 기기·실생활 연동: .ics 캘린더 파일 · 네이버지도/카카오맵 검색 링크 · 1080×1080 공유 카드 PNG(canvas)
   - v3.1: 강수확률은 Open-Meteo daily precipitation_probability_max(그날 하루 최댓값)임을 '(일 최대)'로 표기,
     코스 결과 하단 '코스 문구 복사' 버튼(클립보드 API + textarea/execCommand fallback, 2초 '복사됨 ✓')
   - 재방문: localStorage 코스 보관함(최근 12개) + 조건 기억
   ========================================================================== */
(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) =>
    String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const rb = window.OndarmiRankBattle;
  if (!rb) return;

  const SITE = rb.site;
  const VERSION = 'v3.4';
  const OPEN_METEO = 'https://api.open-meteo.com/v1/forecast';
  const WEATHER_TIMEOUT_MS = 8000;
  const WEATHER_SLOW_MS = 4000;
  const GEO_TIMEOUT_MS = 6000;
  const STORE_ARCHIVE = 'ondarmi-rank-battle:v3:planner-courses';
  const STORE_PREFS = 'ondarmi-rank-battle:v3:planner-prefs';
  const ARCHIVE_MAX = 12;
  const NUM = ['一', '二', '三'];
  const WD = ['일', '월', '화', '수', '목', '금', '토'];

  // --------------------------------------------------------------------------
  // 도시 (Open-Meteo 좌표) · 일정 · 동행
  // --------------------------------------------------------------------------
  const CITIES = [
    { id: 'seoul', name: '서울', search: '서울', lat: 37.5665, lon: 126.978 },
    { id: 'namyangju', name: '남양주·구리', search: '남양주', lat: 37.6443, lon: 127.2297 },
    { id: 'incheon', name: '인천', search: '인천', lat: 37.4563, lon: 126.7052 },
    { id: 'daejeon', name: '대전', search: '대전', lat: 36.3504, lon: 127.3845 },
    { id: 'daegu', name: '대구', search: '대구', lat: 35.8714, lon: 128.6014 },
    { id: 'gwangju', name: '광주', search: '광주', lat: 35.1595, lon: 126.8526 },
    { id: 'busan', name: '부산', search: '부산', lat: 35.1796, lon: 129.0756 },
    { id: 'jeju', name: '제주', search: '제주', lat: 33.4996, lon: 126.5312 },
  ];
  const GEO_CITY = { id: 'geo', name: '현재 위치', search: '', lat: null, lon: null };

  const SLOTS = [
    { id: 'evening', name: '밤', sub: '18:30', startH: 18, startM: 30, hours: 3 },
    { id: 'halfday', name: '반나절', sub: '13:00', startH: 13, startM: 0, hours: 5 },
    { id: 'fullday', name: '하루 종일', sub: '10:00', startH: 10, startM: 0, hours: 9 },
  ];
  const COMPS = [
    { id: 'solo', name: '혼자' },
    { id: 'duo', name: '연인·친구' },
    { id: 'family', name: '가족·반려동물' },
  ];
  const DATES = [
    { id: 'today', name: '오늘' },
    { id: 'tomorrow', name: '내일' },
    { id: 'weekend', name: '주말' },
  ];

  // --------------------------------------------------------------------------
  // 날씨 모드 4종
  // --------------------------------------------------------------------------
  const MODES = {
    precip: { id: 'precip', name: '비·눈', tag: '실내 코스', cls: 'm-precip', note: '비·눈을 피해 실내 위주로' },
    freeze: { id: 'freeze', name: '한파', tag: '영하 실내 코스', cls: 'm-freeze', note: '영하 바람을 피해 따뜻한 실내 위주로' },
    heat: { id: 'heat', name: '무더위', tag: '냉방 실내 코스', cls: 'm-heat', note: '더위를 피해 냉방 좋은 실내와 저녁 시간 위주로' },
    mild: { id: 'mild', name: '쾌적 야외', tag: '산책·테라스 코스', cls: 'm-mild', note: '야외 활동하기 좋은 날씨라 산책·테라스 위주로' },
  };

  // WMO 날씨 코드 → 한국어 (Open-Meteo 문서 기준)
  const WMO = {
    0: '맑음', 1: '대체로 맑음', 2: '구름 조금', 3: '흐림', 45: '안개', 48: '안개',
    51: '약한 이슬비', 53: '이슬비', 55: '짙은 이슬비', 56: '어는 이슬비', 57: '어는 이슬비',
    61: '약한 비', 63: '비', 65: '강한 비', 66: '어는 비', 67: '어는 비',
    71: '약한 눈', 73: '눈', 75: '많은 눈', 77: '눈 알갱이',
    80: '약한 소나기', 81: '소나기', 82: '강한 소나기', 85: '소낙눈', 86: '많은 소낙눈',
    95: '뇌우', 96: '우박 동반 뇌우', 99: '우박 동반 뇌우',
  };
  const WET_CODES = new Set([51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75, 77, 80, 81, 82, 85, 86, 95, 96, 99]);

  // --------------------------------------------------------------------------
  // 업종별 한 줄 설명 (실제 20개 업종 key 그대로)
  // --------------------------------------------------------------------------
  const CAT_NOTE = {
    'places-cafes': '커피·빵과 함께 앉아 있기 좋은 카페·베이커리',
    'products-food-coffee': '한 잔의 온기를 채우는 커피',
    'services-restaurant-brands': '실내에서 든든하게 먹는 외식 한 끼',
    'services-retail-convenience': '지나가며 간식·음료를 챙기는 편의점',
    'services-food': '집에서 바로 받아 먹는 배달·밀키트',
    'software-ecommerce-shopping': '집에서 편하게 둘러보는 쇼핑 앱',
    'software-ecommerce-secondhand': '안 쓰는 물건을 정리하는 중고거래 앱',
    'content-tv-kdramas': '집에서 몰아보는 K-드라마 홈시네마',
    'content-music-kpop': '기분을 띄우는 K-Pop 플레이리스트',
    'content-tv-anime': '가족과 함께 보기 좋은 애니메이션 홈시네마',
    'content-gaming-mobile': '한 판 가볍게 즐기는 모바일 게임',
    'software-ai': '코스 정리에도 쓸 수 있는 AI 도구',
    'software-os-browsers': '집에서 쓰기 편한 웹 브라우저',
    'animals-dogs': '야외 산책의 동반자 — 인기 견종',
    'animals-cats': '집에서 함께 쉬는 고양이',
    'animals-plants': '산책길에 들르기 좋은 식물·가드닝',
    'places-study-cafes': '조용히 앉아 공부·작업하는 스터디카페',
    'places-travel-countries': '다음 여행지를 떠올리는 여행지',
    'activities-social': '보드게임 카페·방탈출·노래방 같은 놀이 활동',
    'products-health-massage': '하루 끝을 풀어 주는 마사지·리커버리 기기',
  };

  // 지도 길찾기 링크를 붙이는 오프라인·장소형 업종
  const PLACE_CATS = new Set([
    'places-cafes',
    'products-food-coffee',
    'services-restaurant-brands',
    'services-retail-convenience',
    'places-study-cafes',
    'activities-social',
  ]);

  // --------------------------------------------------------------------------
  // 코스 규칙표 — 날씨 모드 4 × 동행 3 × 일정 3 = 36 (실제 20개 업종 key만 사용)
  //   precip(비·눈): 실내 온기 코스 · freeze(한파): 영하 실내 · heat(무더위): 냉방 실내
  //   mild(쾌적 야외): 산책·테라스
  // --------------------------------------------------------------------------
  const COURSE_TABLE = {
    precip: {
      solo: {
        evening: ['products-food-coffee', 'services-restaurant-brands', 'content-tv-kdramas'],
        halfday: ['places-cafes', 'places-study-cafes', 'services-restaurant-brands'],
        fullday: ['places-cafes', 'services-restaurant-brands', 'content-tv-anime'],
      },
      duo: {
        evening: ['places-cafes', 'services-restaurant-brands', 'content-tv-kdramas'],
        halfday: ['places-cafes', 'activities-social', 'services-restaurant-brands'],
        fullday: ['products-food-coffee', 'activities-social', 'services-restaurant-brands'],
      },
      family: {
        evening: ['services-food', 'content-tv-kdramas', 'products-health-massage'],
        halfday: ['places-cafes', 'services-restaurant-brands', 'products-health-massage'],
        fullday: ['places-cafes', 'services-restaurant-brands', 'content-tv-anime'],
      },
    },
    freeze: {
      solo: {
        evening: ['products-food-coffee', 'services-food', 'content-tv-kdramas'],
        halfday: ['places-study-cafes', 'places-cafes', 'services-restaurant-brands'],
        fullday: ['places-study-cafes', 'services-restaurant-brands', 'places-cafes'],
      },
      duo: {
        evening: ['places-cafes', 'services-restaurant-brands', 'content-tv-kdramas'],
        halfday: ['places-cafes', 'activities-social', 'services-restaurant-brands'],
        fullday: ['places-cafes', 'services-restaurant-brands', 'activities-social'],
      },
      family: {
        evening: ['services-food', 'content-tv-kdramas', 'products-health-massage'],
        halfday: ['places-cafes', 'services-restaurant-brands', 'products-health-massage'],
        fullday: ['places-cafes', 'services-restaurant-brands', 'content-tv-anime'],
      },
    },
    heat: {
      solo: {
        evening: ['products-food-coffee', 'services-restaurant-brands', 'content-gaming-mobile'],
        halfday: ['places-cafes', 'places-study-cafes', 'services-restaurant-brands'],
        fullday: ['places-cafes', 'services-restaurant-brands', 'content-tv-kdramas'],
      },
      duo: {
        evening: ['products-food-coffee', 'services-restaurant-brands', 'activities-social'],
        halfday: ['places-cafes', 'services-restaurant-brands', 'content-tv-kdramas'],
        fullday: ['places-cafes', 'activities-social', 'services-restaurant-brands'],
      },
      family: {
        evening: ['services-food', 'content-tv-kdramas', 'products-health-massage'],
        halfday: ['places-cafes', 'services-restaurant-brands', 'products-health-massage'],
        fullday: ['places-cafes', 'services-restaurant-brands', 'content-tv-anime'],
      },
    },
    mild: {
      solo: {
        evening: ['places-cafes', 'services-restaurant-brands', 'activities-social'],
        halfday: ['animals-plants', 'places-cafes', 'services-restaurant-brands'],
        fullday: ['animals-plants', 'places-cafes', 'services-restaurant-brands'],
      },
      duo: {
        evening: ['places-cafes', 'services-restaurant-brands', 'activities-social'],
        halfday: ['animals-plants', 'places-cafes', 'activities-social'],
        fullday: ['animals-plants', 'services-restaurant-brands', 'activities-social'],
      },
      family: {
        evening: ['animals-dogs', 'services-restaurant-brands', 'places-cafes'],
        halfday: ['animals-dogs', 'places-cafes', 'activities-social'],
        fullday: ['animals-dogs', 'places-cafes', 'services-restaurant-brands'],
      },
    },
  };

  const ROLE_BY_SLOT = {
    evening: ['시작 — 저녁 전 한 잔·온기', '메인 — 저녁 한 끼', '마무리 — 밤'],
    halfday: ['시작 — 오후 첫 코스', '메인 — 가운데 코스', '마무리 — 저녁 전'],
    fullday: ['시작 — 오전', '메인 — 점심·낮', '마무리 — 오후'],
  };

  // --------------------------------------------------------------------------
  // 상태
  // --------------------------------------------------------------------------
  const S = {
    ready: false,
    city: null,
    dateOpt: 'today',
    slot: 'evening',
    comp: 'duo',
    weather: null, // Open-Meteo 성공 결과
    manual: { temp: 5, wet: false },
    // v3.4 — WFI 시뮬레이터 · 오류 분류 · 즐겨찾기
    wfiMode: null,          // 사용자가 1클릭으로 고른 대상 날씨 모드 (null = 기본: 쾌적 야외 비교)
    wfiFavs: [],            // localStorage 즐겨찾기 시나리오 [{mode, comp, slot, ts}]
    weatherErrorKind: '',   // '' | timeout | empty | offline | http | json | network
    weatherErrorDetail: '', // 예: 'HTTP 500'
    weatherStatus: 'loading', // loading | slow | timeout | error | manual | ready
    weatherSeq: 0,
    geoPending: false,
    geoSeq: 0,
    geoNote: '',
    course: null,
    archive: [],
    prefs: {},
    _wxShown: null,
    // v3.4 — WFI 시뮬레이터 · 오류 분류 · 즐겨찾기
    wfiMode: null,          // 사용자가 1클릭으로 고른 대상 날씨 모드 (null = 기본: 기준 날씨의 반대)
    wfiFavs: [],            // localStorage 즐겨찾기 시나리오 [{mode, comp, slot, ts}]
    weatherErrorKind: '',   // '' | timeout | empty | offline | http | json | network
    weatherErrorDetail: '', // 예: 'HTTP 500'
  };

  // --------------------------------------------------------------------------
  // 작은 도우미
  // --------------------------------------------------------------------------
  const round1 = (n) => Math.round(Number(n) * 10) / 10;
  const round2 = (n) => Math.round(Number(n) * 100) / 100;
  const pad2 = (n) => String(n).padStart(2, '0');

  function weekdayOf(iso) {
    const [y, m, d] = String(iso).split('-').map(Number);
    return new Date(Date.UTC(y, m - 1, d)).getUTCDay();
  }
  function addDaysIso(iso, n) {
    const [y, m, d] = String(iso).split('-').map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d + n));
    return `${dt.getUTCFullYear()}-${pad2(dt.getUTCMonth() + 1)}-${pad2(dt.getUTCDate())}`;
  }
  function kstToday() {
    try {
      return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul' }).format(new Date());
    } catch (e) {
      return new Date().toISOString().slice(0, 10);
    }
  }
  function kstHour() {
    try {
      return Number(new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Seoul', hour: '2-digit', hour12: false }).format(new Date())) % 24;
    } catch (e) {
      return new Date().getHours();
    }
  }
  function mmdd(iso) {
    return `${Number(iso.slice(5, 7))}.${Number(iso.slice(8, 10))}`;
  }
  function dateLabelOf(iso) {
    return `${mmdd(iso)} (${WD[weekdayOf(iso)]})`;
  }
  const slotOf = (id) => SLOTS.find((s) => s.id === id) || SLOTS[0];
  const compOf = (id) => COMPS.find((c) => c.id === id) || COMPS[0];

  function defaultSlot() {
    const h = kstHour();
    if (h >= 17 || h < 4) return 'evening';
    if (h >= 11) return 'halfday';
    return 'fullday';
  }

  // --------------------------------------------------------------------------
  // 저장소 — 코스 보관함 · 조건 기억 (실패해도 화면은 계속 동작)
  // --------------------------------------------------------------------------
  function loadArchive() {
    try {
      const v = JSON.parse(window.localStorage.getItem(STORE_ARCHIVE) || '[]');
      if (!Array.isArray(v)) return [];
      return v.filter(
        (c) => c && typeof c.id === 'string' && typeof c.dateStr === 'string' && Array.isArray(c.steps) && c.steps.length === 3
      );
    } catch (e) {
      return [];
    }
  }
  function persistArchive() {
    try {
      window.localStorage.setItem(STORE_ARCHIVE, JSON.stringify(S.archive));
    } catch (e) {
      /* 저장 실패해도 화면은 계속 */
    }
  }
  function loadPrefs() {
    try {
      const v = JSON.parse(window.localStorage.getItem(STORE_PREFS) || '{}');
      return v && typeof v === 'object' ? v : {};
    } catch (e) {
      return {};
    }
  }
  function savePrefs() {
    try {
      window.localStorage.setItem(
        STORE_PREFS,
        JSON.stringify({ cityId: S.city ? S.city.id : 'seoul', dateOpt: S.dateOpt, slot: S.slot, comp: S.comp })
      );
    } catch (e) {
      /* noop */
    }
  }

  // --------------------------------------------------------------------------
  // 날씨 판정
  // --------------------------------------------------------------------------
  function judgeMode(temp, wet) {
    if (wet) return 'precip';
    if (temp <= 0) return 'freeze';
    if (temp >= 28) return 'heat';
    return 'mild';
  }

  function dayIndexFor(days, opt) {
    if (!days || !days.length) return 0;
    if (opt === 'today') return 0;
    if (opt === 'tomorrow') return Math.min(1, days.length - 1);
    for (let i = 0; i < days.length; i++) if (weekdayOf(days[i].time) === 6) return i;
    return days.length - 1;
  }

  function computedDateFor(opt) {
    const t = kstToday();
    if (opt === 'today') return t;
    if (opt === 'tomorrow') return addDaysIso(t, 1);
    let d = t;
    for (let i = 0; i < 7; i++) {
      if (weekdayOf(d) === 6) return d;
      d = addDaysIso(d, 1);
    }
    return d;
  }

  function dateStrFor(opt) {
    if (S.weather && S.weather.ok) return S.weather.days[dayIndexFor(S.weather.days, opt)].time;
    return computedDateFor(opt);
  }

  // 선택한 날짜·일정의 날씨 뷰 (없으면 null)
  function weatherView() {
    const cityName = S.city ? S.city.name : '서울';
    if (S.weatherStatus === 'ready' && S.weather && S.weather.ok) {
      const days = S.weather.days;
      const idx = dayIndexFor(days, S.dateOpt);
      const d = days[idx];
      const cur = S.weather.current;
      const isToday = idx === 0;
      const temp = isToday ? round1(cur.temp) : round1((d.tmax + d.tmin) / 2);
      const wet = d.pop >= 50 || WET_CODES.has(d.code) || (isToday && (cur.precip > 0 || WET_CODES.has(cur.code)));
      const codeShown = isToday ? cur.code : d.code; // 오늘은 지금 날씨 코드로 카드·근거 문장을 통일
      return {
        src: 'open-meteo',
        manual: false,
        isToday,
        dateStr: d.time,
        cityName,
        temp,
        tmax: round1(d.tmax),
        tmin: round1(d.tmin),
        pop: d.pop,
        code: codeShown,
        cond: WMO[codeShown] || '날씨',
        precip: isToday ? round2(cur.precip) : null,
        wind: isToday ? round1(cur.wind) : null,
        curTemp: round1(cur.temp),
        curCode: cur.code,
        curTime: cur.time,
        mode: judgeMode(temp, wet),
      };
    }
    if (S.weatherStatus === 'manual') {
      const t = S.manual.temp;
      return {
        src: 'manual',
        manual: true,
        isToday: S.dateOpt === 'today',
        dateStr: dateStrFor(S.dateOpt),
        cityName,
        temp: t,
        tmax: null,
        tmin: null,
        pop: null,
        code: null,
        cond: S.manual.wet ? '비·눈(직접 선택)' : '직접 고른 기온',
        precip: null,
        wind: null,
        mode: judgeMode(t, S.manual.wet),
      };
    }
    return null;
  }

  function whySentence(v, slotId, compId) {
    const M = MODES[v.mode];
    const slotName = slotOf(slotId).name;
    const compName = compOf(compId).name;
    if (v.wfi) {
      const B = MODES[v.baseMode || 'freeze'] || MODES.freeze;
      return `판도 역전 시뮬레이터 — ${B.name} 기준 칸에서 ${M.name} 모드로 바꿀 때의 ${compName} ${slotName} 3단계(가정). ${M.note}`;
    }
    if (v.manual) {
      return `직접 고른 ${v.temp}°C${v.mode === 'precip' ? ' · 비·눈' : ''} 기준으로 ${M.note} ${compName} ${slotName} 3단계를 골랐어요.`;
    }
    if (v.isToday) {
      return `지금 ${v.cityName} ${v.curTemp}°C · ${WMO[v.curCode] || v.cond} · 오늘 강수확률 ${v.pop}% (일\u00a0최대)${
        v.precip > 0 ? ` · 강수 ${v.precip}mm` : ''
      } · 바람 ${v.wind}km/h — ${M.note} ${compName} ${slotName} 3단계를 골랐어요.`;
    }
    return `${mmdd(v.dateStr)} ${v.cityName} 최저 ${v.tmin}°C · 최고 ${v.tmax}°C · ${v.cond} · 강수확률 ${v.pop}% (일\u00a0최대) — ${M.note} ${compName} ${slotName} 3단계를 골랐어요.`;
  }

  function weatherSummary(c) {
    const w = c.w;
    const M = MODES[c.mode];
    if (w.wfi) {
      const B = MODES[w.baseMode || 'freeze'] || MODES.freeze;
      return `${M.name} 모드 가정 (판도 역전 시뮬레이터: ${B.name} → ${M.name})`;
    }
    if (w.manual) return `${M.name} 모드 · 직접 고른 ${w.temp}°C${c.mode === 'precip' ? ' · 비·눈' : ''}`;
    if (w.isToday) {
      return `${M.name} 모드 · 지금 ${w.curTemp}°C · ${WMO[w.curCode] || w.cond} · 강수확률 ${w.pop}% (일\u00a0최대)${
        w.precip > 0 ? ` · 강수 ${w.precip}mm` : ''
      } · 바람 ${w.wind}km/h`;
    }
    return `${M.name} 모드 · 최저 ${w.tmin}°C / 최고 ${w.tmax}°C · ${w.cond} · 강수확률 ${w.pop}% (일\u00a0최대)`;
  }

  // --------------------------------------------------------------------------
  // v3.2 정적 기본 코스(#defaultCourse) — JS 없이도 index.html 에 박혀 있는 서울 기본 3단계를
  // 실시간 날씨·선택 조건으로 다시 계산해 갱신한다. 실패하면 정적 기본 코스를 그대로 둔다.
  // --------------------------------------------------------------------------
  const DC_STATIC_STATE = '실시간 Open-Meteo 연동 중 — 연결되면 이 기본 코스가 오늘 실제 날씨 모드로 자동 갱신됩니다';
  const DC_FAIL_STATE = '실시간 날씨를 불러오지 못해 서울 기준 기본 시나리오(한파 · 실내 3단계)를 그대로 보여드립니다';
  const DC_OUTDOOR = new Set(['animals-dogs', 'animals-plants']);
  const DC_MODE_WHY = {
    freeze: '영하·강수 대비 <b>한파 모드</b>(0°C↓ · 비·눈 포함)는 야외 산책 업종(강아지·식물 및 가드닝)을 빼고 <b>실내 3단계</b>만 고릅니다.',
    precip: '비·눈(강수확률 50%↑) <b>실내 모드</b>는 우산 없이 이어지는 <b>실내 3단계</b>만 고릅니다.',
    heat: '무더위(28°C↑) <b>냉방 실내 모드</b>는 냉방 좋은 <b>실내 3단계</b>만 고릅니다.',
    mild: '쾌적 야외(1~27°C) 모드라 산책·테라스가 가능한 <b>야외 업종</b>을 1단계로 올립니다.',
  };
  const DC_MODE_RULE = {
    precip: '강수확률 50%↑ 또는 비·눈 날씨 코드 → 우산 없이 이어지는 실내 3단계',
    freeze: '기온 0°C↓ → 영하 바람을 피해 따뜻한 실내 3단계',
    heat: '기온 28°C↑ → 냉방 좋은 실내·저녁 시간 3단계',
    mild: '기온 1~27°C → 산책·테라스가 가능한 야외 우선 3단계',
  };
  const DC_DATE_NAME = { today: '오늘', tomorrow: '내일', weekend: '주말' };
  let DC_STATIC = null;
  let _dcKey = '';

  // --------------------------------------------------------------------------
  // v3.4 날씨-순위 판도 역전 지수 (Weather-Flip Index) — 스냅샷 실수치만으로 계산
  // build_pages.py wfi_stats() · wfi_html() 과 같은 계산·같은 문구를 JS에서도 다시 그린다.
  // --------------------------------------------------------------------------
  function wfiStats() {
    const st = rb.getState();
    const ins = st.ins || { categories: [] };
    const rcBy = new Map((ins.categories || []).map((c) => [c.key, c]));
    const comps = ['solo', 'duo', 'family'];
    const slots = ['evening', 'halfday', 'fullday'];
    let flip = 0, out = 0, cells = 0, narrow = 0, widen = 0, same = 0, dsum = 0;
    comps.forEach((cp) => {
      slots.forEach((sl) => {
        const a = COURSE_TABLE.freeze[cp][sl][0];
        const b = COURSE_TABLE.mild[cp][sl][0];
        cells += 1;
        if (a !== b) flip += 1;
        if (DC_OUTDOOR.has(b)) out += 1;
        const ra = rcBy.get(a);
        const rb2 = rcBy.get(b);
        const d = Number(rb2.gap12_pct) - Number(ra.gap12_pct);
        dsum += d;
        if (d < -0.05) narrow += 1;
        else if (d > 0.05) widen += 1;
        else same += 1;
      });
    });
    const precipDiff = comps.reduce(
      (n, cp) => n + slots.filter((sl) => COURSE_TABLE.freeze[cp][sl][0] !== COURSE_TABLE.precip[cp][sl][0]).length,
      0
    );
    return { cells, flip, out, pct: (flip / cells) * 100, avg: Math.round((dsum / cells) * 10) / 10, narrow, widen, same, precipDiff };
  }

  function signed1(n) {
    const a = Math.abs(Number(n)).toFixed(1);
    return Number(n) > 0 ? '+' + a : Number(n) < 0 ? '−' + a : '±' + a;
  }

  const WFI_RANGE = { freeze: '0°C↓', precip: '비·눈', heat: '28°C↑', mild: '1~27°C' };

  // 원문 주소를 화면에 보여줄 때만 한글 슬러그로 디코드(링크 href는 원본 URL 그대로)
  function originPath(url) {
    const raw = String(url || '').replace(/^https?:\/\//, '');
    try {
      return raw.split('/').map((seg) => { try { return decodeURIComponent(seg); } catch (e) { return seg; } }).join('/');
    } catch (e) {
      return raw;
    }
  }

  function wfiCardHtml(kind, key) {
    const c = catOf(key);
    const rc = rb.getIns(key) || {};
    const b = c.rankings[0];
    const t2 = c.rankings[1] || null;
    const M = kind === 'before' ? MODES.freeze : MODES[S.wfiMode || 'mild'];
    const meta =
      t2 && rc.gap12 != null
        ? `2위 ${esc(t2.name)} ${rb.f2(t2.score)}점과 ${rb.f2(rc.gap12)}점(${Number(rc.gap12_pct).toFixed(1)}%) 차`
        : '';
    return `<div class="wfi-card wfi-${kind}" id="wfi${kind === 'before' ? 'Before' : 'After'}" data-cat="${esc(key)}" data-brand-id="${esc(b.id)}" data-regime="${esc(rc.regime || '')}" data-gap-pct="${Number(rc.gap12_pct || 0).toFixed(1)}">
        <p class="wfi-ck"><span class="wc-mode ${M.cls}">${esc(M.name)}</span> ${kind === 'before' ? '기준 · 0°C↓ 실내' : '바뀌면 · ' + esc(WFI_RANGE[S.wfiMode || 'mild'])}</p>
        <p class="wfi-cat"><a href="cat/${esc(key)}/index.html">${esc(c.name_ko)}</a> <span class="regime-badge ${esc(rc.regime_code || 'contest')}">${esc(rc.regime || '')}</span></p>
        <p class="wfi-brand"><span class="wfi-rank">AI 추천 1위</span><b>${esc(b.name)}</b><span class="wfi-sc">${rb.f2(b.score)}점</span></p>
        <p class="wfi-meta">${meta}</p>
        <p class="wfi-links"><a class="wfi-origin" data-origin="genrank" href="${esc(b.url)}" target="_blank" rel="noopener">GenRank.com 원문 · ${esc(originPath(b.url))} ↗</a><a class="wfi-origin wfi-origin-cat" data-origin="genrank" href="${esc(c.url)}" target="_blank" rel="noopener">업종 원문 · ${esc(originPath(c.url))} ↗</a></p>
      </div>`;
  }

  function wfiVerdictHtml(ka, kb, flipped) {
    const compName = compOf(S.comp).name;
    const slotName = slotOf(S.slot).name;
    const ra = rb.getIns(ka) || {};
    const rb2 = rb.getIns(kb) || {};
    const ba = catOf(ka).rankings[0];
    const bb = catOf(kb).rankings[0];
    const dgap = Number(rb2.gap12_pct) - Number(ra.gap12_pct);
    if (flipped) {
      const outdoor = DC_OUTDOOR.has(kb);
      const tag = outdoor ? '실내 → 야외' : '같은 실내';
      return `<b class="wf-flip">뒤집힘 ▲</b> ${compName} × ${slotName}: 1위 <b>${esc(ba.name)} ${rb.f2(ba.score)}점</b>(${esc(catOf(ka).name_ko)}) → <b>${esc(bb.name)} ${rb.f2(bb.score)}점</b>(${esc(catOf(kb).name_ko)}) · ${tag} · 1위 격차율 ${Number(ra.gap12_pct).toFixed(1)}% → ${Number(rb2.gap12_pct).toFixed(1)}% (${signed1(dgap)}%p)`;
    }
    return `<b class="wf-same">그대로</b> ${compName} × ${slotName}: ${esc(MODES[S.wfiMode || 'mild'].name)} 모드에서도 1단계는 ${esc(catOf(ka).name_ko)} ${esc(ba.name)} ${rb.f2(ba.score)}점 — 이 칸의 1위는 뒤집히지 않습니다.`;
  }

  function renderWfi() {
    const root = $('#wfi');
    if (!root || !S.ready) return;
    const st = wfiStats();
    const target = S.wfiMode || 'mild';
    const ka = COURSE_TABLE.freeze[S.comp][S.slot][0];
    const kb = COURSE_TABLE[target][S.comp][S.slot][0];
    const flipped = ka !== kb;
    const scoreEl = $('#wfiScore');
    const pctEl = $('#wfiPct');
    const defEl = $('#wfiDef');
    const pairEl = $('#wfiPair');
    const verdictEl = $('#wfiVerdict');
    if (scoreEl) scoreEl.textContent = `${st.flip}/${st.cells}`;
    if (pctEl) pctEl.textContent = `${st.pct.toFixed(1)}%`;
    if (defEl) {
      defEl.innerHTML = `동행×일정 9칸에서 <b>한파</b> ↔ <b>${esc(MODES[target].name)}</b>로 바꿀 때 <b>1단계 AI 추천 1위 브랜드가 뒤집히는 칸</b>. 실내→야외 ${st.out}칸 · 뒤집힌 뒤 1위 격차율 평균 <b>${signed1(st.avg)}%p</b>(${st.narrow}칸 좁아짐 · ${st.widen}칸 넓어짐 · ${st.same}칸 그대로) · 비·눈↔한파 1단계가 다른 칸 ${st.precipDiff}/9.`;
    }
    if (pairEl) {
      pairEl.innerHTML = `${wfiCardHtml('before', ka)}<div class="wfi-arrow" aria-hidden="true">→</div>${wfiCardHtml('after', kb)}`;
    }
    if (verdictEl) verdictEl.innerHTML = wfiVerdictHtml(ka, kb, flipped);
    $$('#wfiModes .wfi-mode').forEach((b) => {
      const on = b.dataset.wfiMode === target;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    root.dataset.target = target;
    root.dataset.comp = S.comp;
    root.dataset.slot = S.slot;
    currentWfi = { mode: target, comp: S.comp, slot: S.slot, ka, kb, flipped, stats: st };
    renderWfiFavs();
  }

  function renderWfiFavs() {
    const ul = $('#wfiFavs');
    if (!ul) return;
    if (!S.wfiFavs.length) {
      ul.innerHTML = '<li class="wfi-fav-empty">즐겨찾기한 시나리오가 여기에 쌓입니다 — ☆ 즐겨찾기를 누르면 이 브라우저(localStorage)에 저장되고 다음에 열 때 그대로 복원됩니다.</li>';
      return;
    }
    ul.innerHTML = S.wfiFavs.map((f) => {
      const kb = COURSE_TABLE[f.mode][f.comp][f.slot][0];
      const b = catOf(kb) ? catOf(kb).rankings[0] : null;
      const name = b ? `${catOf(kb).name_ko} ${b.name}` : '업종';
      return `<li><button type="button" class="wfi-fav-chip" data-act="wfi-fav-open" data-fav-id="${esc(f.id)}" title="이 시나리오를 다시 보기">${esc(MODES[f.mode].name)} × ${esc(compOf(f.comp).name)} × ${esc(slotOf(f.slot).name)} → ${esc(name)}</button></li>`;
    }).join('') + '<li><button type="button" class="wfi-fav-chip wfi-fav-clear" data-act="wfi-fav-clear">비우기</button></li>';
  }

  function toggleWfiFav() {
    if (!currentWfi) return;
    const id = `${currentWfi.mode}|${currentWfi.comp}|${currentWfi.slot}`;
    const idx = S.wfiFavs.findIndex((f) => f.id === id);
    if (idx >= 0) {
      S.wfiFavs.splice(idx, 1);
      rb.toast('즐겨찾기에서 뺐어요');
    } else {
      S.wfiFavs.unshift({ id, mode: currentWfi.mode, comp: currentWfi.comp, slot: currentWfi.slot, ts: Date.now() });
      S.wfiFavs = S.wfiFavs.slice(0, 8);
      rb.toast('이 시나리오를 즐겨찾기에 넣었어요 — 다음에 열어도 이 비교가 그대로입니다');
    }
    saveWfiFavs();
    renderWfiFavs();
    const btn = $('#wfiFav');
    if (btn) {
      const on = S.wfiFavs.some((f) => f.id === id);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.textContent = on ? '★ 즐겨찾기' : '☆ 즐겨찾기';
    }
  }

  function openWfiFav(id) {
    const f = S.wfiFavs.find((x) => x.id === id);
    if (!f) return;
    if (!COMPS.some((c) => c.id === f.comp) || !SLOTS.some((s) => s.id === f.slot)) return;
    S.comp = f.comp;
    S.slot = f.slot;
    S.wfiMode = f.mode;
    savePrefs();
    renderCompChips();
    renderSlotChips();
    renderWfi();
    renderWeatherCard();
    gotoSection('wfi');
    rb.toast('즐겨찾기한 시나리오를 다시 열었어요');
  }

  function wfiShareText() {
    if (!currentWfi) return '';
    const st = wfiStats();
    const w = rb.getState().week || '';
    const ra = rb.getIns(currentWfi.ka) || {};
    const rb2 = rb.getIns(currentWfi.kb) || {};
    const ba = catOf(currentWfi.ka).rankings[0];
    const bb = catOf(currentWfi.kb).rankings[0];
    const lines = [
      `[날씨-순위 판도 역전 지수 (Weather-Flip Index) ${st.flip}/${st.cells}칸]`,
      `날씨가 한파 → ${MODES[currentWfi.mode].name}로 바뀌면, ${compOf(currentWfi.comp).name} × ${slotOf(currentWfi.slot).name} 칸의 1단계 AI 추천 1위가`,
      `${catOf(currentWfi.ka).name_ko} ${ba.name} ${rb.f2(ba.score)}점 → ${catOf(currentWfi.kb).name_ko} ${bb.name} ${rb.f2(bb.score)}점${currentWfi.flipped ? '으로 뒤집힙니다' : '으로 그대로입니다'}`,
      `(1위 격차율 ${Number(ra.gap12_pct).toFixed(1)}% → ${Number(rb2.gap12_pct).toFixed(1)}%)`,
      `전체: 한파↔쾌적 야외에서 1위가 뒤집히는 칸 ${st.flip}/${st.cells}(${st.pct.toFixed(1)}%) · 실내→야외 ${st.out}칸 · 격차율 평균 ${signed1(st.avg)}%p`,
      `출처: GenRank.com · 측정 주 ${w} · 원문: ${catOf(currentWfi.ka).rankings[0].url} · ${catOf(currentWfi.kb).rankings[0].url}`,
      `온닮이 랭크 대전 ${VERSION} · ${SITE}/`,
    ];
    return lines.join('\n');
  }

  function wfiShareCard() {
    if (!currentWfi) {
      rb.toast('먼저 날씨 모드를 골라 주세요');
      return;
    }
    const dataUrl = drawWfiCard(currentWfi);
    if (!dataUrl) {
      rb.toast('공유 카드를 만들지 못했어요. 다시 시도해 주세요');
      return;
    }
    downloadBlob(`ondarmi-wfi-${currentWfi.mode}-${currentWfi.comp}-${currentWfi.slot}.png`, dataUrlToBlob(dataUrl));
    rb.toast('날씨-순위 판도 역전 공유 카드(1080×1080 PNG)를 내려받았어요');
  }

  function wfiDownloadIcs() {
    if (!currentWfi) {
      rb.toast('먼저 날씨 모드를 골라 주세요');
      return;
    }
    const slot = slotOf(currentWfi.slot);
    const week = rb.getState().week || '';
    const ra = rb.getIns(currentWfi.ka) || {};
    const rb2 = rb.getIns(currentWfi.kb) || {};
    const ba = catOf(currentWfi.ka).rankings[0];
    const bb = catOf(currentWfi.kb).rankings[0];
    const today = kstToday();
    const [y, m, d] = today.split('-').map(Number);
    const startUtc = new Date(Date.UTC(y, m - 1, d, slot.startH, slot.startM, 0) - 9 * 3600 * 1000);
    const endUtc = new Date(startUtc.getTime() + slot.hours * 3600 * 1000);
    const desc = [
      `날씨-순위 판도 역전 지수 (Weather-Flip Index) — ${MODES[currentWfi.mode].name} 시나리오`,
      `${compOf(currentWfi.comp).name} × ${slotOf(currentWfi.slot).name} 칸의 1단계 비교`,
      `한파: ${catOf(currentWfi.ka).name_ko} ${ba.name} ${rb.f2(ba.score)}점 (1위 격차율 ${Number(ra.gap12_pct).toFixed(1)}%)`,
      `${MODES[currentWfi.mode].name}: ${catOf(currentWfi.kb).name_ko} ${bb.name} ${rb.f2(bb.score)}점 (1위 격차율 ${Number(rb2.gap12_pct).toFixed(1)}%)`,
      `전체 ${currentWfi.stats.flip}/${currentWfi.stats.cells}칸 뒤집힘 · 실내→야외 ${currentWfi.stats.out}칸`,
      `출처: GenRank.com · 측정 주 ${week} · ${SITE}/`,
    ].join('\n');
    const lines = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      `PRODID:-//ondarmi-rank-battle//${VERSION} WFI//KO`,
      'CALSCALE:GREGORIAN',
      'METHOD:PUBLISH',
      'BEGIN:VEVENT',
      `UID:ondarmi-wfi-${icsDateTimeUTC(new Date())}-${currentWfi.mode}@startupinsight108-pixel.github.io`,
      `DTSTAMP:${icsDateTimeUTC(new Date())}`,
      `DTSTART:${icsDateTimeUTC(startUtc)}`,
      `DTEND:${icsDateTimeUTC(endUtc)}`,
      `SUMMARY:${icsEscape(`판도 역전 ${MODES[currentWfi.mode].name} 시나리오 · ${slotOf(currentWfi.slot).name} 코스 (${ba.name} → ${bb.name})`)}`,
      `LOCATION:${icsEscape('웹 시뮬레이터 · ' + SITE)}`,
      `DESCRIPTION:${icsEscape(desc)}`,
      `URL:${SITE}/`,
      'END:VEVENT',
      'END:VCALENDAR',
    ];
    const text = lines.map(icsFold).join('\r\n') + '\r\n';
    downloadBlob(`ondarmi-wfi-${currentWfi.mode}.ics`, new Blob([text], { type: 'text/calendar;charset=utf-8' }));
    rb.toast('WFI 시나리오 .ics 캘린더 파일을 내려받았어요');
  }

  function drawWfiCard(w) {
    const cv = $('#wfiCard');
    if (!cv || !cv.getContext) return '';
    const ctx = cv.getContext('2d');
    const W = 1080;
    const H = 1080;
    const INK = '#1c1813';
    const HANJI = '#f6efe2';
    const GOLD = '#c99c4e';
    const CRIMSON = '#a63429';
    const MUTED = '#6a583c';
    const SERIF = '"Noto Serif CJK KR", "Noto Serif KR", "Nanum Myeongjo", Batang, serif';
    const SANS = '"Noto Sans CJK KR", "Noto Sans KR", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif';
    const st = wfiStats();
    const ra = rb.getIns(w.ka) || {};
    const rb2 = rb.getIns(w.kb) || {};
    const ca = catOf(w.ka);
    const cb = catOf(w.kb);
    const ba = ca.rankings[0];
    const bb = cb.rankings[0];
    ctx.clearRect(0, 0, W, H);
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, '#f9f3e7');
    g.addColorStop(1, '#eee2c9');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = 'rgba(106, 88, 60, 0.055)';
    ctx.lineWidth = 1;
    for (let yy = 12; yy < H; yy += 12) {
      ctx.beginPath();
      ctx.moveTo(0, yy);
      ctx.lineTo(W, yy);
      ctx.stroke();
    }
    ctx.strokeStyle = GOLD;
    ctx.lineWidth = 5;
    ctx.strokeRect(30, 30, W - 60, H - 60);
    ctx.strokeStyle = 'rgba(166, 52, 41, .55)';
    ctx.lineWidth = 2;
    ctx.strokeRect(46, 46, W - 92, H - 92);
    ctx.textBaseline = 'top';
    ctx.textAlign = 'left';
    ctx.fillStyle = MUTED;
    ctx.font = `600 26px ${SANS}`;
    ctx.fillText(`온닮이 랭크 대전 ${VERSION} · 날씨가 뒤집는 AI 추천 판도`, 88, 88);
    ctx.fillStyle = INK;
    ctx.font = `900 58px ${SERIF}`;
    ctx.fillText('날씨-순위 판도 역전 지수', 88, 140);
    ctx.fillStyle = CRIMSON;
    ctx.font = `800 40px ${SANS}`;
    ctx.fillText(`${st.flip}/${st.cells}칸 뒤집힘 (${st.pct.toFixed(1)}%)`, 88, 224);
    ctx.fillStyle = MUTED;
    ctx.font = `600 25px ${SANS}`;
    ctx.fillText(`한파 ↔ ${MODES[w.mode].name} · 실내→야외 ${st.out}칸 · 격차율 평균 ${signed1(st.avg)}%p`, 88, 282);
    ctx.strokeStyle = GOLD;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(88, 330);
    ctx.lineTo(W - 88, 330);
    ctx.stroke();
    ctx.fillStyle = MUTED;
    ctx.font = `700 30px ${SANS}`;
    ctx.fillText(`${compOf(w.comp).name} × ${slotOf(w.slot).name} 칸 — 1단계 AI 추천 1위 비교`, 88, 356);
    const rows = [
      { M: MODES.freeze, cat: ca, b: ba, rc: ra },
      { M: MODES[w.mode], cat: cb, b: bb, rc: rb2 },
    ];
    rows.forEach((r, i) => {
      const y = 420 + i * 190;
      ctx.fillStyle = 'rgba(201, 156, 78, .16)';
      roundRectPath(ctx, 88, y, W - 176, 168, 12);
      ctx.fill();
      ctx.strokeStyle = 'rgba(201, 156, 78, .6)';
      ctx.lineWidth = 1.5;
      roundRectPath(ctx, 88, y, W - 176, 168, 12);
      ctx.stroke();
      ctx.fillStyle = CRIMSON;
      roundRectPath(ctx, 110, y + 24, 210, 52, 8);
      ctx.fill();
      ctx.fillStyle = HANJI;
      ctx.font = `800 27px ${SANS}`;
      ctx.fillText(r.M.name, 124, y + 36);
      ctx.fillStyle = MUTED;
      ctx.font = `600 25px ${SANS}`;
      ctx.fillText(r.cat.name_ko, 110, y + 92);
      fitFont(ctx, r.b.name, 480, 46, 900, SERIF);
      ctx.fillStyle = INK;
      ctx.fillText(r.b.name, 110, y + 118);
      ctx.textAlign = 'right';
      ctx.fillStyle = CRIMSON;
      ctx.font = `800 30px ${SANS}`;
      ctx.fillText(`AI 추천 ${r.b.rank}위`, W - 116, y + 52);
      ctx.fillStyle = INK;
      ctx.font = `800 40px ${SANS}`;
      ctx.fillText(`${rb.f2(r.b.score)}점`, W - 116, y + 96);
      ctx.fillStyle = MUTED;
      ctx.font = `600 23px ${SANS}`;
      ctx.fillText(`1위 격차율 ${Number(r.rc.gap12_pct).toFixed(1)}%`, W - 116, y + 140);
      ctx.textAlign = 'left';
    });
    ctx.fillStyle = INK;
    ctx.font = `900 34px ${SERIF}`;
    ctx.fillText(w.flipped ? '뒤집힘 ▲' : '그대로', 88, 820);
    ctx.strokeStyle = GOLD;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(88, 880);
    ctx.lineTo(W - 88, 880);
    ctx.stroke();
    ctx.fillStyle = '#4a3a25';
    ctx.font = `700 29px ${SANS}`;
    ctx.fillText(`출처: GenRank.com · 측정 주 ${rb.getState().week || ''} (방법론 v${rb.getState().method || ''})`, 88, 902);
    ctx.fillStyle = MUTED;
    ctx.font = `500 21px ${SANS}`;
    ctx.fillText('GenRank.com AI 추천 랭킹 실데이터 × 날씨 모드 전환 · 지어낸 수치 없음', 88, 946);
    ctx.fillText('제작 존킴(Johnkim) · startupinsight108-pixel.github.io/ondarmi-rank-battle', 88, 982);
    ctx.save();
    ctx.translate(W - 148, H - 148);
    ctx.rotate(-0.06);
    ctx.strokeStyle = CRIMSON;
    ctx.lineWidth = 5;
    ctx.fillStyle = 'rgba(166, 52, 41, .08)';
    roundRectPath(ctx, -52, -52, 104, 104, 10);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = CRIMSON;
    ctx.font = `900 40px ${SERIF}`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('逆', 0, 0);
    ctx.restore();
    try {
      return cv.toDataURL('image/png');
    } catch (e) {
      return '';
    }
  }

  function loadWfiFavs() {
    try {
      const v = JSON.parse(window.localStorage.getItem('ondarmi-rank-battle:v3:wfi-favs') || '[]');
      return Array.isArray(v) ? v.filter((f) => f && MODES[f.mode] && COMPS.some((c) => c.id === f.comp) && SLOTS.some((s) => s.id === f.slot)).slice(0, 8) : [];
    } catch (e) {
      return [];
    }
  }
  function saveWfiFavs() {
    try {
      window.localStorage.setItem('ondarmi-rank-battle:v3:wfi-favs', JSON.stringify(S.wfiFavs));
    } catch (e) {
      /* 저장 실패해도 화면은 계속 */
    }
  }

  function dcMoveInfo(r, prevAvailable) {
    if (prevAvailable === false) return ['지난주 순위 없음(이번 주 첫 측정)', 'mv mv-same'];
    const prev = r.previous_rank;
    if (prev == null) return ['신규 진입', 'mv mv-new'];
    const delta = Number(prev) - Number(r.rank);
    if (delta > 0) return [`▲ ${delta} · 지난주 ${prev}위 → 이번 주 ${r.rank}위`, 'mv mv-up'];
    if (delta < 0) return [`▼ ${-delta} · 지난주 ${prev}위 → 이번 주 ${r.rank}위`, 'mv mv-down'];
    return [`변동 없음 · 지난주 ${prev}위 → 이번 주 ${r.rank}위`, 'mv mv-same'];
  }

  function dcStepHtml(key, i, v, slot, comp) {
    const cat = catOf(key);
    if (!cat) return '';
    const rc = rb.getIns(key) || {};
    const b = cat.rankings[0];
    const top2 = cat.rankings[1] || null;
    const top3 = cat.rankings[2] || null;
    const week = rb.getState().week || '';
    const mv = dcMoveInfo(b, rc.prev_available !== false);
    const roles = ROLE_BY_SLOT[slot] || ROLE_BY_SLOT.evening;
    const regimeCode = rc.regime_code || 'contest';
    const gap = rc.gap12 != null ? rb.f2(rc.gap12) : '';
    const gapPct = rc.gap12_pct != null ? `${Number(rc.gap12_pct).toFixed(1)}%` : '';
    const share = rc.top3_share_pct != null ? `${Number(rc.top3_share_pct).toFixed(1)}%` : '';
    const lead = DC_MODE_WHY[v.mode].replace(/<[^>]+>/g, '').replace(/\.$/, '');
    const reason =
      `${lead}. GenRank.com ${cat.name_ko}에서 AI 추천 ${b.rank}위 ${b.name} ${rb.f2(b.score)}점` +
      (top2 ? ` — 2위 ${top2.name}(${rb.f2(top2.score)}점)와 ${gap}점(1위의 ${gapPct}) 차 「${rc.regime}」, 상위 3개 점유율 ${share}.` : '.');
    const ev = [
      `<li class="ev-regime"><span class="ev-k">이번 주 판정</span> <span class="regime-badge ${esc(regimeCode)}" title="1·2위 격차율 ${gapPct} · 상위 3개 점유율 ${share}">${esc(rc.regime || '')}</span></li>`,
      `<li><span class="ev-k">1·2위 격차</span> <b>${gap}점</b> (1위의 ${gapPct})</li>`,
    ];
    if (top2) ev.push(`<li><span class="ev-k">2위</span> ${esc(top2.name)} ${rb.f2(top2.score)}점</li>`);
    if (top3) ev.push(`<li><span class="ev-k">3위</span> ${esc(top3.name)} ${rb.f2(top3.score)}점</li>`);
    if (share) ev.push(`<li><span class="ev-k">상위 3개 점유율</span> ${share}</li>`);
    ev.push(`<li><span class="ev-k">지난주 대비</span> <span class="${mv[1]}">${esc(mv[0])}</span></li>`);
    const q = encodeURIComponent(`${b.name} ${S.city.search || S.city.name}`);
    const links = [];
    if (PLACE_CATS.has(key)) {
      links.push(`<a class="map-link" href="https://map.naver.com/p/search/${q}" target="_blank" rel="noopener">네이버지도에서 찾기</a>`);
      links.push(`<a class="map-link" href="https://map.kakao.com/link/search/${q}" target="_blank" rel="noopener">카카오맵에서 찾기</a>`);
    } else {
      links.push('<span class="no-map">온라인·집에서 즐기는 업종이라 지도 링크는 붙이지 않았어요</span>');
    }
    links.push(`<a class="cstep-articles" href="${esc(b.url)}" target="_blank" rel="noopener">브랜드 원문 · GenRank.com</a>`);
    links.push(`<a class="cstep-articles" href="${esc(cat.url)}" target="_blank" rel="noopener">업종 원문 · GenRank.com</a>`);
    links.push(`<span class="cstep-src">출처: GenRank.com · 측정 주 ${esc(week)}</span>`);
    return `<li class="cstep" id="dcStep${i + 1}" data-step="${i + 1}" data-cat="${esc(key)}" data-brand-id="${esc(b.id)}" data-brand-rank="${b.rank}" data-regime="${esc(rc.regime || '')}" data-gap-pct="${Number(rc.gap12_pct || 0).toFixed(1)}">
      <div class="cstep-no" aria-hidden="true">${NUM[i]}</div>
      <div class="cstep-body">
        <p class="cstep-role">${esc(roles[i])}</p>
        <h3 class="cstep-cat"><a href="cat/${esc(key)}/index.html">${esc(cat.name_ko)}</a> <a class="cstep-catsrc" href="${esc(cat.url)}" target="_blank" rel="noopener">업종 원문 · GenRank.com</a></h3>
        <div class="cstep-brandrow">
          <span class="cstep-rank">AI 추천 ${b.rank}위</span>
          <a class="cstep-brand" href="brand/${esc(b.id)}/index.html">${esc(b.name)}</a>
          <span class="cstep-score">${rb.f2(b.score)}점</span>
        </div>
        <p class="cstep-note">${esc(CAT_NOTE[key] || '')} — GenRank.com ${esc(cat.name_ko)} 업종 ${b.rank}위.</p>
        <ul class="cstep-evidence" aria-label="${esc(cat.name_ko)} GenRank 데이터 근거">${ev.join('')}</ul>
        <p class="cstep-reason"><b>왜 이 단계인가 — 날씨 × GenRank 판도</b> ${esc(reason)}</p>
        <p class="cstep-links">${links.join('')}</p>
      </div>
    </li>`;
  }

  function dcWhyHtml(v, cell) {
    const slotName = slotOf(S.slot).name;
    const compName = compOf(S.comp).name;
    const names = cell.map((k) => {
      const c = catOf(k);
      return c ? c.name_ko : k;
    });
    const tops = cell.map((k) => {
      const c = catOf(k);
      return c ? c.rankings[0] : null;
    });
    const rcs = cell.map((k) => rb.getIns(k) || {});
    const parts = cell.map((k, i) => `${esc(names[i])} 1위 <b>${esc(tops[i].name)} ${rb.f2(tops[i].score)}점</b>`);
    const regimes = rcs.map((rc) => `<b>${esc(rc.regime || '')}</b>`).join('·');
    const gaps = rcs.map((rc) => `${rb.f2(rc.gap12)}점(${Number(rc.gap12_pct).toFixed(1)}%)`).join(' · ');
    return (
      `<strong>왜 이 3단계인가</strong> — ${esc(whySentence(v, S.slot, S.comp))} ${DC_MODE_WHY[v.mode]} ` +
      `${esc(slotName)} × ${esc(compName)}: GenRank.com ${parts.join(' → ')}. ` +
      `세 업종의 이번 주 판정은 각각 ${regimes} — 1·2위 격차 ${gaps}입니다.`
    );
  }

  // --------------------------------------------------------------------------
  // v3.3 「GenRank 판도 역전 × 날씨 민감도」 시그널 보드
  // build_pages.py dc_signal_html() 과 같은 스냅샷 수치·같은 문구를 JS에서도 다시 계산한다.
  // --------------------------------------------------------------------------
  function dcSignalHtml() {
    const st = rb.getState();
    const ins = st.ins || { categories: [], overall: { counts: { up: 0, down: 0, same: 0, new: 0 } } };
    const rcBy = new Map((ins.categories || []).map((c) => [c.key, c]));
    const o = ins.overall || {};
    const cnt = o.counts || { up: 0, down: 0, same: 0, new: 0 };
    const usedSet = new Set();
    Object.keys(COURSE_TABLE).forEach((md) =>
      Object.keys(COURSE_TABLE[md]).forEach((cp) => Object.keys(COURSE_TABLE[md][cp]).forEach((sl) => COURSE_TABLE[md][cp][sl].forEach((k) => usedSet.add(k))))
    );
    const used = Array.from(usedSet).sort();
    const nUsed = used.length;
    const weak = used
      .filter((k) => rcBy.get(k) && Number(rcBy.get(k).gap12_pct) < 20)
      .sort((a, b) => Number(rcBy.get(a).gap12_pct) - Number(rcBy.get(b).gap12_pct) || (a < b ? -1 : a > b ? 1 : 0));
    const nWeak = weak.length;
    const weakPct = ((nWeak / nUsed) * 100).toFixed(1) + '%';
    const thin = rcBy.get(weak[0]);
    const weakTxt = weak.map((k) => `${esc(rcBy.get(k).name_ko)} ${Number(rcBy.get(k).gap12_pct).toFixed(1)}%`).join(' · ');
    const changed = [];
    (ins.categories || []).forEach((c) => {
      if (c.prev_available === false || !c.top1) return;
      const prev = c.top1.previous_rank;
      if (prev == null || Number(prev) === 1) return;
      const sc = catOf(c.key);
      const pl = sc && sc.rankings ? sc.rankings.find((r) => Number(r.previous_rank) === 1) : null;
      if (pl) changed.push({ c, pl });
    });
    const chTxt = changed.map(({ c, pl }) => `${esc(c.name_ko)}: ${esc(pl.name)} → ${esc(c.top1.name)}`).join(' · ');
    const chAllUsed = changed.length > 0 && changed.every(({ c }) => usedSet.has(c.key));
    const nFlipArr = [];
    const sameSlots = new Set();
    const rows = COMPS.map((cp) => {
      const cells = SLOTS.map((sl) => {
        const fk = COURSE_TABLE.freeze[cp.id][sl.id][0];
        const mk = COURSE_TABLE.mild[cp.id][sl.id][0];
        const flip = DC_OUTDOOR.has(mk);
        if (flip) nFlipArr.push(1);
        else sameSlots.add(sl.name);
        const cls = flip ? 'dm-flip' : 'dm-same';
        const tag = flip ? '▲ 야외로 뒤집힘' : '그대로 · 실내';
        return `<td class="dm-cell ${cls}"><span class="dm-chain"><a href="cat/${esc(fk)}/index.html">${esc(catOf(fk).name_ko)}</a> → <a href="cat/${esc(mk)}/index.html">${esc(catOf(mk).name_ko)}</a></span><span class="dm-tag ${cls}">${tag}</span></td>`;
      }).join('');
      return `<tr><th scope="row">${esc(cp.name)}</th>${cells}</tr>`;
    }).join('\n');
    const nFlip = nFlipArr.length;
    const nCells = COMPS.length * SLOTS.length;
    const nSame = nCells - nFlip;
    const flipPct = ((nFlip / nCells) * 100).toFixed(1) + '%';
    const headCells = SLOTS.map((sl) => `<th scope="col">${esc(sl.name)} <span>${esc(sl.sub)}</span></th>`).join('');
    const sameTxt = Array.from(sameSlots).sort().join('·');
    const outBy = {};
    ['freeze', 'precip', 'heat', 'mild'].forEach((md) => {
      let n = 0;
      COMPS.forEach((cp) => SLOTS.forEach((sl) => COURSE_TABLE[md][cp.id][sl.id].forEach((k) => { if (DC_OUTDOOR.has(k)) n += 1; })));
      outBy[md] = n;
    });
    const indoorZero = outBy.freeze === 0 && outBy.precip === 0 && outBy.heat === 0;
    const outTxt = indoorZero ? '<b>야외 업종이 한 번도 쓰이지 않았습니다</b>(0회)' : `야외 업종 ${outBy.freeze + outBy.precip + outBy.heat}회`;
    const nMoved = cnt.up + cnt.down;
    const nRanked = cnt.up + cnt.down + cnt.same + cnt.new;
    const movedPct = ((nMoved / nRanked) * 100).toFixed(1) + '%';
    return `<div class="dc-signal" id="dcSignal" data-weak="${nWeak}" data-used="${nUsed}" data-flipped="${nFlip}" data-cells="${nCells}" data-changed="${changed.length}" data-moved="${nMoved}" data-ranked="${nRanked}" aria-label="GenRank 판도 역전 × 날씨 민감도 요약">
      <p class="ds-h">GenRank 판도 역전 × 날씨 민감도 — 이번 주 스냅샷에서 자동 계산한 4개 지표</p>
      <ul class="ds-tiles">
        <li class="ds-tile"><span class="ds-k">판도 역전 감시 지수</span><span class="ds-v"><b>${nWeak}</b><small>/${nUsed} 업종</small></span><span class="ds-u">${weakPct}</span><span class="ds-d">코스 규칙표 ${nUsed}개 업종 중 1·2위 격차율 20% 미만(경합·혼전) ${nWeak}개 — 다음 주 1위가 뒤집혀도 놀랍지 않은 업종. 가장 얇은 1위는 ${esc(thin.name_ko)} ${rb.f2(thin.gap12)}점(${Number(thin.gap12_pct).toFixed(1)}%) 차 — ${esc(thin.top1.name)} ${rb.f2(thin.top1.score)}점 vs ${esc(thin.top2.name)} ${rb.f2(thin.top2.score)}점.</span><span class="ds-more">경합·혼전 ${nWeak}개: ${weakTxt}</span></li>
        <li class="ds-tile"><span class="ds-k">이번 주 1위 교체</span><span class="ds-v"><b>${changed.length}</b><small>곳</small></span><span class="ds-d">20개 업종 중 1위가 바뀐 업종 — ${chTxt}.${chAllUsed ? ' 모두 코스 규칙표 12개 업종 안.' : ''}</span></li>
        <li class="ds-tile"><span class="ds-k">날씨 뒤집기 민감도</span><span class="ds-v"><b>${nFlip}</b><small>/${nCells} 칸</small></span><span class="ds-u">${flipPct}</span><span class="ds-d">동행×일정 ${nCells}칸 중 한파 1단계 → 쾌적 야외 1단계가 실내→야외로 뒤집히는 칸 ${nFlip}. 그대로인 ${nSame}칸은 모두 ‘${esc(sameTxt)}’ 일정이며, 한파·비·눈·무더위 모드(각 9칸)에는 ${outTxt}.</span><span class="ds-more">쾌적 야외 27칸 중 야외 업종 ${outBy.mild}칸(모두 1단계) · 한파·비·눈·무더위는 야외 ${indoorZero ? 0 : outBy.freeze + outBy.precip + outBy.heat}회</span></li>
        <li class="ds-tile"><span class="ds-k">주간 순위 요동</span><span class="ds-v"><b>${nMoved}</b><small>/${nRanked} 카드</small></span><span class="ds-u">${movedPct}</span><span class="ds-d">순위 변동 집계 대상 ${nRanked}장 중 순위가 바뀐 카드 ${nMoved}장(상승 ${cnt.up} · 하락 ${cnt.down}). 변동 없음 ${cnt.same}장 · 신규 진입 ${cnt.new}장. 편의점 15장은 이번 주 첫 측정이라 제외.</span></li>
      </ul>
      <p class="table-hint">표를 좌우로 밀면 전체 열이 보입니다 →</p>
      <div class="table-scroll">
      <table class="dc-matrix">
        <caption>날씨 민감도 매트릭스 — 동행×일정 ${nCells}칸의 1단계가 한파(실내)에서 쾌적 야외(1~27°C)로 갈 때. ${nFlip}칸이 야외 업종으로 뒤집히고 ${nSame}칸(모두 ‘${esc(sameTxt)}’)은 그대로입니다.</caption>
        <thead><tr><th scope="col">동행 · 일정</th>${headCells}</tr></thead>
        <tbody>
${rows}
        </tbody>
      </table>
      </div>
      <p class="dm-note" id="dmNote">표 읽는 법 — 왼쪽 업종이 한파 모드 1단계, 오른쪽 업종이 쾌적 야외 모드 1단계입니다. 모두 GenRank.com 측정 주 ${esc(st.week || '')} 각 업종 AI 추천 1위 브랜드를 쓰는 업종이며, 업종 이름을 누르면 그 업종 1위 브랜드·격차·추천 코스로 이동합니다.</p>
    </div>`;
  }

  function dcCrossHtml(comp, slot, curMode) {
    const st = rb.getState();
    const o =
      (st.ins && st.ins.overall) || {
        category_count: 20,
        card_count: 300,
        brand_count: 292,
        avg_gap_pct: 0,
        regime_counts: { 독주: 0, 경합: 0, 혼전: 0 },
      };
    const used = new Set();
    Object.keys(COURSE_TABLE).forEach((md) =>
      Object.keys(COURSE_TABLE[md]).forEach((cp) =>
        Object.keys(COURSE_TABLE[md][cp]).forEach((sl) => COURSE_TABLE[md][cp][sl].forEach((k) => used.add(k)))
      )
    );
    const order = ['freeze', 'precip', 'heat', 'mild'];
    const XSLOT = 'halfday';
    const rows = order
      .map((md) => {
        const cell = COURSE_TABLE[md][comp][XSLOT];
        const Mm = MODES[md];
        const cells = cell
          .map((k) => {
            const c = catOf(k);
            const b = c ? c.rankings[0] : null;
            return `<span class="dft-cell"><a href="cat/${esc(k)}/index.html">${esc(c ? c.name_ko : k)}</a>${b ? ` <b>${esc(b.name)}</b> ${rb.f2(b.score)}점` : ''}</span>`;
          })
          .join(' → ');
        const outdoors = cell.some((k) => DC_OUTDOOR.has(k));
        const kind = outdoors ? '<span class="dft-kind out">야외 포함</span>' : '<span class="dft-kind in">실내 3단계</span>';
        return `<tr${md === curMode ? ' class="is-default"' : ''}><th scope="row"><span class="wc-mode ${Mm.cls}">${esc(Mm.name)}</span> <span class="dft-rule">${esc(DC_MODE_RULE[md])}</span> ${kind}</th><td>${cells}</td></tr>`;
      })
      .join('\n');
    const fz = COURSE_TABLE.freeze[comp].halfday;
    const ml = COURSE_TABLE.mild[comp].halfday;
    const chain = (ks) =>
      ks
        .map((k) => {
          const c = catOf(k);
          return `${esc(c.name_ko)}(${esc(c.rankings[0].name)})`;
        })
        .join(' → ');
    const mlc = catOf(ml[0]);
    const flip =
      `<b>실내 ↔ 실외가 뒤집히는 지점</b> — 같은 ‘${esc(compOf(comp).name)} · 반나절’ 조건에서 한파 모드는 ${chain(fz)}(실내 3단계)이지만, ` +
      `쾌적 야외 모드는 1단계가 <b>${esc(mlc.name_ko)}(${esc(mlc.rankings[0].name)} ${rb.f2(mlc.rankings[0].score)}점)</b>로 바뀝니다. ` +
      `동행×일정 9개 조합 모두에서 한파(실내)와 쾌적 야외(야외) 코스가 달라지고, 9개 중 7개는 1단계가 야외 업종으로 뒤집힙니다. 한파 모드에는 야외 업종이 한 번도 쓰이지 않습니다.`;
    const filter =
      `<b>${o.category_count}개 업종 · ${o.card_count}개 브랜드 카드(고유 브랜드 ${o.brand_count}곳)</b> 스냅샷 → 코스 규칙표가 쓰는 <b>${used.size}개 업종</b>(장소·활동·먹거리·홈엔터) ` +
      `→ 오늘의 조건(<b>${esc(MODES[curMode].name)} × ${esc(slotOf(slot).name)} × ${esc(compOf(comp).name)}</b>) = <b>3개 업종</b> → 각 업종 AI 추천 <b>1위 3개 브랜드</b>만 사용. 순위·점수는 지어내지 않고 GenRank.com API v2 실응답 그대로입니다.`;
    const rc = o.regime_counts || {};
    const method =
      `<b>GenRank 판도 지수</b> = ① 1·2위 격차율 (1위−2위)÷1위×100 → 격차율 20%↑ 또는 상위 3개 점유율 50%↑ <b>독주</b>, 격차율 5%↓이면서 점유율 40%↓ <b>혼전</b>, 그 밖 <b>경합</b> ` +
      `② 상위 3개 점유율 = 상위 3개 점수 합÷상위 15개 점수 합×100 ③ 주간 변동 = 지난주 순위 → 이번 주 순위. ` +
      `전체 20개 업종 평균 격차율 ${Number(o.avg_gap_pct).toFixed(1)}%, 독주 ${rc['독주'] ?? 0} · 경합 ${rc['경합'] ?? 0} · 혼전 ${rc['혼전'] ?? 0} 업종.`;
    return `<h3 class="dc-cross-h">날씨가 실내·실외를 뒤집는다 — GenRank 판도 지수 × 날씨 교차 인사이트</h3>
      ${dcSignalHtml()}
      <p class="dc-filter" id="dcFilter">${filter}</p>
      <p class="table-hint">표를 좌우로 밀면 전체 열이 보입니다 →</p>
      <div class="table-scroll">
      <table class="dc-flip-table">
        <caption>같은 조건(${esc(compOf(comp).name)} · 반나절)에서 날씨 모드 4종이 고르는 3단계 — 한파(실내)와 쾌적 야외(야외)에서 1단계가 뒤집힙니다</caption>
        <thead><tr><th scope="col">날씨 모드 · 규칙</th><th scope="col">GenRank 1위 브랜드로 짠 3단계</th></tr></thead>
        <tbody>
${rows}
        </tbody>
      </table>
      </div>
      <p class="dc-flip-note" id="dcFlipNote">${flip}</p>
      <p class="dc-method" id="dcMethod">${method}</p>`;
  }

  function dcMiniHtml(v, cell) {
    const M = MODES[v.mode];
    const items = cell
      .map((k, i) => {
        const cat = catOf(k);
        if (!cat) return '';
        const rc = rb.getIns(k) || {};
        const b = cat.rankings[0];
        const mv = dcMoveInfo(b, rc.prev_available !== false);
        const gap = rc.gap12 != null ? rb.f2(rc.gap12) : '';
        const gp = rc.gap12_pct != null ? Number(rc.gap12_pct).toFixed(1) : '';
        return `<li class="dc-mini-li"><a class="dc-mini-link" href="#dcStep${i + 1}"><span class="dc-mini-no" aria-hidden="true">${NUM[i]}</span><span class="dc-mini-body"><span class="dc-mini-l1"><span class="dc-mini-cat">${esc(cat.name_ko)}</span> <b>${esc(b.name)}</b> <span class="dc-mini-score">${rb.f2(b.score)}점</span> <span class="regime-badge ${esc(rc.regime_code || 'contest')}">${esc(rc.regime || '')}</span></span><span class="dc-mini-l2">AI 추천 ${b.rank}위 · 1·2위 격차 ${gap}점(${gp}%) · <span class="${mv[1]}">${esc(mv[0])}</span></span></span></a><a class="dc-mini-src" href="${esc(b.url)}" target="_blank" rel="noopener">원문</a></li>`;
      })
      .join('\n');
    return `<p class="dc-mini-h">오늘의 추천 코스 3단계 <span>${esc(S.city.name)} · ${esc(M.name)} × ${esc(compOf(S.comp).name)} × ${esc(slotOf(S.slot).name)} · 측정 주 ${esc(rb.getState().week || '')}</span></p><ol class="dc-mini-list">${items}</ol><p class="dc-mini-foot">각 단계를 누르면 아래 카드(점수·격차·판정·원문 링크)로 이동 · 출처: GenRank.com · 측정 주 ${esc(rb.getState().week || '')}</p>`;
  }

  function dcSetState(txt, cls) {
    const el = $('#dcLiveState');
    if (!el) return;
    el.className = 'dc-live' + (cls ? ' ' + cls : '');
    el.innerHTML = `<span class="dc-live-dot" aria-hidden="true"></span>${txt}`;
  }

  function captureDcStatic() {
    const steps = $('#dcSteps');
    const why = $('#dcWhy');
    const badge = $('#dcModeBadge');
    const title = $('#defaultCourseTitle');
    const cross = $('#dcCross');
    if (!steps || !why || !badge || !title || !cross) return;
    DC_STATIC = {
      steps: steps.innerHTML,
      mini: ($('#dcMini') ? $('#dcMini').innerHTML : ''),
      why: why.innerHTML,
      badgeCls: badge.className,
      badgeTxt: badge.textContent,
      title: title.innerHTML,
      cross: cross.innerHTML,
    };
  }

  function restoreDcStatic() {
    if (!DC_STATIC) return;
    const steps = $('#dcSteps');
    const why = $('#dcWhy');
    const badge = $('#dcModeBadge');
    const title = $('#defaultCourseTitle');
    const cross = $('#dcCross');
    const root = $('#defaultCourse');
    if (steps) steps.innerHTML = DC_STATIC.steps;
    if (why) why.innerHTML = DC_STATIC.why;
    if (badge) {
      badge.className = DC_STATIC.badgeCls;
      badge.textContent = DC_STATIC.badgeTxt;
    }
    if (title) title.innerHTML = DC_STATIC.title;
    if (cross) cross.innerHTML = DC_STATIC.cross;
    const mini = $('#dcMini');
    if (mini && DC_STATIC.mini) mini.innerHTML = DC_STATIC.mini;
    if (root) {
      root.dataset.source = 'static';
      root.dataset.mode = 'freeze';
      root.dataset.slot = 'evening';
      root.dataset.comp = 'duo';
    }
    _dcKey = '';
  }

  function updateDefaultCourse(v) {
    const root = $('#defaultCourse');
    if (!root || !S.ready) return;
    if (!v) {
      if (S.weatherStatus === 'error' || S.weatherStatus === 'timeout' || S.weatherStatus === 'empty' || S.weatherStatus === 'offline') {
        if (_dcKey) restoreDcStatic();
        dcSetState(DC_FAIL_STATE, 'is-fallback');
      } else if (!_dcKey && (S.weatherStatus === 'loading' || S.weatherStatus === 'slow')) {
        dcSetState(DC_STATIC_STATE, '');
      }
      return;
    }
    if (v && v.wfi) {
      // WFI 시뮬레이터에서 고른 모드 — 기본 코스를 가정 모드로 다시 그린다
      const slot = S.slot;
      const comp = S.comp;
      const cell = COURSE_TABLE[v.mode][comp][slot];
      if (!cell) return;
      const key = ['wfi', v.mode, comp, slot].join('|');
      if (key !== _dcKey) {
        _dcKey = key;
        root.dataset.source = 'wfi';
        root.dataset.mode = v.mode;
        root.dataset.slot = slot;
        root.dataset.comp = comp;
        const badge = $('#dcModeBadge');
        const why = $('#dcWhy');
        const steps = $('#dcSteps');
        const cross = $('#dcCross');
        const title = $('#defaultCourseTitle');
        if (badge) {
          badge.className = `wc-mode ${M.cls}`;
          badge.textContent = `판도 역전 시뮬레이터 · ${M.name} 모드 가정 · ${M.tag}`;
        }
        if (title) title.innerHTML = `판도 역전 시뮬레이터 — ${esc(M.name)}로 바꾸면 <span class="dc-title-sub">${esc(compOf(comp).name)} × ${esc(slotOf(slot).name)} 3단계</span>`;
        if (why) why.innerHTML = dcWhyHtml(v, cell);
        if (steps) steps.innerHTML = cell.map((k, i) => dcStepHtml(k, i, v, slot, comp)).join('\n');
        if (cross) cross.innerHTML = dcCrossHtml(comp, slot, v.mode);
        rb.syncBookmarkButtons();
      }
      dcSetState(`판도 역전 시뮬레이터 — ${esc(M.name)} 모드로 바꿀 때의 코스를 보여드립니다(가정). 실제 날씨 코스는 [실시간 날씨로 갱신]을 눌러 주세요.`, 'is-live');
      return;
    }
    const M = MODES[v.mode];
    const slot = S.slot;
    const comp = S.comp;
    const cell = COURSE_TABLE[v.mode][comp][slot];
    if (!cell) return;
    const key = [v.mode, comp, slot, S.city.id, v.dateStr, v.manual ? 'm' + v.temp : 'x'].join('|');
    if (key !== _dcKey) {
      _dcKey = key;
      root.dataset.source = v.manual ? 'manual' : 'live';
      root.dataset.mode = v.mode;
      root.dataset.slot = slot;
      root.dataset.comp = comp;
      const badge = $('#dcModeBadge');
      const why = $('#dcWhy');
      const steps = $('#dcSteps');
      const cross = $('#dcCross');
      const title = $('#defaultCourseTitle');
      if (badge) {
        badge.className = `wc-mode ${M.cls}`;
        badge.textContent = `${v.manual ? '직접 고른 기온' : S.city.name + ' 실시간'} · ${M.name} · ${M.tag}`;
      }
      if (title) title.innerHTML = `${esc(S.city.name)} ${esc(DC_DATE_NAME[S.dateOpt] || '오늘')} ${esc(slotOf(slot).name)} 추천 코스 <span class="dc-title-sub">${esc(M.name)} × ${esc(compOf(comp).name)} 3단계</span>`;
      if (why) why.innerHTML = dcWhyHtml(v, cell);
      if (steps) steps.innerHTML = cell.map((k, i) => dcStepHtml(k, i, v, slot, comp)).join('\n');
      if (cross) cross.innerHTML = dcCrossHtml(comp, slot, v.mode);
      const mini = $('#dcMini');
      if (mini) mini.innerHTML = dcMiniHtml(v, cell);
      rb.syncBookmarkButtons();
    }
    const wx = v.manual
      ? `직접 고른 ${v.temp}°C${v.mode === 'precip' ? ' · 비·눈' : ''}`
      : v.isToday
      ? `지금 ${v.curTemp}°C · ${WMO[v.curCode] || v.cond} · 강수확률 ${v.pop}% (일\u00a0최대)${v.precip > 0 ? ` · 강수 ${v.precip}mm` : ''}`
      : `${mmdd(v.dateStr)} ${v.cond} · 최저 ${v.tmin}° / 최고 ${v.tmax}° · 강수확률 ${v.pop}% (일\u00a0최대)`;
    dcSetState(`실시간 Open-Meteo 연동 완료 · ${esc(S.city.name)} ${esc(wx)} → ${esc(M.name)} 모드로 아래 3단계를 다시 계산했습니다`, 'is-live');
  }

  // --------------------------------------------------------------------------
  // 날씨 카드 + 상태 UI (로딩 · 느림 · 8초 타임아웃 · 실패 → 기온 직접 선택)
  // --------------------------------------------------------------------------
  function weatherStateHtml(st) {
    if (st === 'loading') {
      return `<p class="wx-msg"><span class="spinner" aria-hidden="true"></span>오늘 날씨를 불러오고 있어요… <small>보통 1초 안에 끝나요. 8초가 지나도 응답이 없으면 다시 시도 버튼을 보여드릴게요.</small></p>`;
    }
    if (st === 'slow') {
      return `<p class="wx-msg wx-slow">날씨 응답이 조금 느려요. 잠시만 더 기다려 주세요… <small>8초까지 기다린 뒤에도 응답이 없으면 다시 시도 버튼을 보여드릴게요.</small></p>`;
    }
    if (st === 'timeout' || st === 'error' || st === 'empty' || st === 'offline') {
      // v3.4: 빈 결과 · 오프라인 · HTTP · JSON 오류를 각각 다른 문구로 안내 (classifyWeatherError)
      const kind = S.weatherErrorKind || { offline: 'offline', timeout: 'timeout', empty: 'empty' }[st] || 'network';
      const detail = S.weatherErrorDetail ? ` (${S.weatherErrorDetail})` : '';
      const lead = {
        timeout: '날씨 응답이 8초를 넘어 요청을 멈췄어요.',
        empty: '날씨 데이터가 비어 있어요(빈 결과).',
        offline: '오프라인 상태예요. 연결이 돌아오면 자동으로 다시 시도할게요.',
        http: `날씨를 불러오지 못했어요${detail}.`,
        json: '날씨 응답을 해석하지 못했어요(JSON 오류).',
        network: '날씨를 불러오지 못했어요 (네트워크 오류).',
      }[kind] || '날씨를 불러오지 못했어요 (네트워크 오류).';
      return `<div class="wx-fallback" id="wxFallback" data-kind="${kind}">
        <p class="wx-msg wx-err"><strong>${lead}</strong> 기온을 직접 고르면 같은 규칙으로 코스를 만들 수 있어요. 아래 기본 코스와 판도 역전 비교는 그대로입니다.</p>
        <label class="wx-manual-label" for="manualTemp">기온 직접 선택 <output id="manualTempOut" for="manualTemp">${S.manual.temp}°C</output></label>
        <input type="range" id="manualTemp" min="-15" max="35" step="1" value="${S.manual.temp}" aria-label="기온 직접 선택 (섭씨)">
        <label class="wx-wet"><input type="checkbox" id="manualWet"${S.manual.wet ? ' checked' : ''}> 비·눈 예보</label>
        <button type="button" class="btn btn-sm btn-ghost" data-act="weather-retry">날씨 다시 시도</button>
      </div>`;
    }
    if (st === 'manual') {
      return `<div class="wx-fallback" id="wxFallback">
        <p class="wx-msg"><strong>직접 고른 기온 ${S.manual.temp}°C${S.manual.wet ? ' · 비·눈' : ''}</strong>으로 코스를 만듭니다.</p>
        <label class="wx-manual-label" for="manualTemp">기온 직접 선택 <output id="manualTempOut" for="manualTemp">${S.manual.temp}°C</output></label>
        <input type="range" id="manualTemp" min="-15" max="35" step="1" value="${S.manual.temp}" aria-label="기온 직접 선택 (섭씨)">
        <label class="wx-wet"><input type="checkbox" id="manualWet"${S.manual.wet ? ' checked' : ''}> 비·눈 예보</label>
        <button type="button" class="btn btn-sm btn-ghost" data-act="weather-retry">날씨 다시 시도</button>
      </div>`;
    }
    return '';
  }

  function canMake() {
    return S.ready && (S.weatherStatus === 'ready' || S.weatherStatus === 'manual');
  }

  function renderWeatherCard() {
    const card = $('#weatherCard');
    if (!card) return;
    const st = S.weatherStatus;
    card.dataset.state = st;
    const prev = S._wxShown;
    const rebuild = prev !== st && !(st === 'manual' && (prev === 'error' || prev === 'timeout'));
    if (rebuild) {
      S._wxShown = st;
      const ws = $('#weatherState');
      if (ws) ws.innerHTML = weatherStateHtml(st);
    }

    const cityName = S.city ? S.city.name : '서울';
    const elCity = $('#wcCity');
    const elTemp = $('#wcTemp');
    const elCond = $('#wcCond');
    const elRange = $('#wcRange');
    const elWhy = $('#wcWhy');
    const elMode = $('#wcMode');
    const elNote = $('#wcNote');
    if (elCity) elCity.textContent = cityName;
    if (elNote) {
      elNote.textContent = S.geoNote || '';
      elNote.hidden = !S.geoNote;
    }

    const v = weatherView();
    const btn = $('#btnMakeCourse');
    const ctaNote = $('#ctaNote');
    if (!v) {
      if (elMode) {
        elMode.className = 'wc-mode';
        elMode.textContent =
          st === 'slow'
            ? '날씨 응답이 느려요…'
            : st === 'timeout'
            ? '날씨 응답 시간 초과'
            : st === 'empty'
            ? '날씨 데이터가 비어 있어요'
            : st === 'offline'
            ? '오프라인 상태'
            : st === 'error'
            ? '날씨를 불러오지 못했어요'
            : '날씨 불러오는 중…';
      }
      if (elTemp) elTemp.textContent = '–°';
      if (elCond) {
        elCond.textContent =
          st === 'loading' ? '오늘 날씨를 불러오고 있어요…' : st === 'slow' ? '조금 느려요. 잠시만 더 기다려 주세요…' : '아래에서 기온을 직접 고르면 코스를 만들 수 있어요';
      }
      if (elRange) elRange.textContent = '';
      if (elWhy) {
        elWhy.textContent =
          st === 'error' || st === 'timeout' || st === 'empty' || st === 'offline'
            ? '날씨 없이도 코스를 만들 수 있어요. 아래에서 기온을 직접 고르면 같은 규칙(한파·비·눈·무더위·쾌적 야외)으로 3단계를 짭니다.'
            : '날씨를 불러오는 대로 오늘 날씨에 맞는 3단계 코스를 만들어 드려요.';
      }
      if (btn) btn.disabled = true;
      if (ctaNote) {
        ctaNote.textContent =
          st === 'error' || st === 'timeout' || st === 'empty' || st === 'offline'
            ? '날씨를 불러오지 못했어요 — 아래에서 기온을 직접 고르면 코스를 만들 수 있어요.'
            : '날씨를 불러오는 중이에요… 잠시만요.';
      }
      if (S.ready) updateDefaultCourse(null);
      return;
    }

    const M = MODES[v.mode];
    if (elMode) {
      elMode.className = `wc-mode ${M.cls}`;
      elMode.textContent = `${M.name} · ${M.tag}`;
    }
    if (elTemp) elTemp.textContent = `${v.temp}°`;
    if (elCond) elCond.textContent = v.manual ? `직접 고른 기온 · ${v.cond}` : `${v.cond} · 강수확률 ${v.pop}% (일\u00a0최대)`;
    if (elRange) {
      elRange.textContent = v.manual
        ? ''
        : v.isToday
        ? `최저 ${v.tmin}° / 최고 ${v.tmax}° · 바람 ${v.wind}km/h`
        : `최저 ${v.tmin}° / 최고 ${v.tmax}°`;
    }
    if (elWhy) elWhy.textContent = whySentence(v, S.slot, S.comp);
    if (btn) btn.disabled = !canMake();
    if (ctaNote) {
      ctaNote.textContent =
        st === 'manual'
          ? '직접 고른 기온으로 코스를 만듭니다.'
          : '지역·날짜·일정·동행 고르고 누르면 끝. GenRank 실제 데이터로만.';
    }
    if (S.ready) updateDefaultCourse(v);
  }

  // --------------------------------------------------------------------------
  // Open-Meteo 호출 (4초 느림 안내 · 8초 타임아웃 · 실패 시 fallback)
  // --------------------------------------------------------------------------
  async function fetchWeather(city) {
    if (!city || city.lat == null || city.lon == null) return;
    const seq = ++S.weatherSeq;
    S.weatherStatus = 'loading';
    S.weather = null;
    S.weatherErrorKind = '';
    S.weatherErrorDetail = '';
    renderWeatherCard();

    const ctrl = new AbortController();
    let timedOut = false;
    const slowTimer = setTimeout(() => {
      if (seq === S.weatherSeq && S.weatherStatus === 'loading') {
        S.weatherStatus = 'slow';
        renderWeatherCard();
      }
    }, WEATHER_SLOW_MS);
    const toTimer = setTimeout(() => {
      timedOut = true;
      try {
        ctrl.abort();
      } catch (e) {
        /* noop */
      }
    }, WEATHER_TIMEOUT_MS);

    const url =
      `${OPEN_METEO}?latitude=${encodeURIComponent(city.lat)}&longitude=${encodeURIComponent(city.lon)}` +
      `&current=temperature_2m,precipitation,weather_code,wind_speed_10m` +
      `&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code` +
      `&timezone=Asia%2FSeoul&forecast_days=3`;

    try {
      let res;
      try {
        res = await fetch(url, { signal: ctrl.signal, cache: 'no-store' });
      } catch (e) {
        throw new Error(timedOut ? 'TIMEOUT' : 'NETWORK');
      }
      if (!res.ok) {
        S.weatherErrorKind = 'http';
        S.weatherErrorDetail = 'HTTP ' + res.status;
        throw new Error('HTTP ' + res.status);
      }
      let j;
      try {
        j = await res.json();
      } catch (e) {
        S.weatherErrorKind = 'json';
        S.weatherErrorDetail = 'JSON 오류';
        throw new Error('JSON');
      }
      // v3.4: 응답이 200이어도 실제 값이 비었으면 (빈 결과) 로 분류해 안내한다
      if (!j || !j.current || !j.daily || !Array.isArray(j.daily.time) || !j.daily.time.length) {
        S.weatherErrorKind = 'empty';
        S.weatherErrorDetail = '빈 결과';
        throw new Error('EMPTY');
      }
      if (seq !== S.weatherSeq) return;
      clearTimeout(slowTimer);
      clearTimeout(toTimer);
      const cur = j.current;
      S.weather = {
        ok: true,
        cityId: city.id,
        cityName: city.name,
        lat: city.lat,
        lon: city.lon,
        current: {
          temp: Number(cur.temperature_2m),
          precip: Number(cur.precipitation),
          code: Number(cur.weather_code),
          wind: Number(cur.wind_speed_10m),
          time: String(cur.time || ''),
        },
        days: j.daily.time.map((t, i) => ({
          time: String(t),
          tmax: Number(j.daily.temperature_2m_max[i]),
          tmin: Number(j.daily.temperature_2m_min[i]),
          pop: Number(j.daily.precipitation_probability_max[i]),
          code: Number(j.daily.weather_code[i]),
        })),
        fetchedAt: new Date().toISOString(),
        latitude: j.latitude,
        longitude: j.longitude,
      };
      S.weatherStatus = 'ready';
      renderDateChips();
      renderWeatherCard();
    } catch (err) {
      if (seq !== S.weatherSeq) return;
      clearTimeout(slowTimer);
      clearTimeout(toTimer);
      S.weather = null;
      const cls = classifyWeatherError(err, timedOut);
      S.weatherStatus = cls;
      renderWeatherCard();
    }
  }

  // --------------------------------------------------------------------------
  // v3.4 오류 분류 — 빈 결과 · 오프라인 · HTTP · JSON · 타임아웃을 각각 다른 문구로
  // --------------------------------------------------------------------------
  function classifyWeatherError(err, timedOut) {
    if (timedOut || (err && err.message === 'TIMEOUT')) return 'timeout';
    const msg = String((err && err.message) || '');
    if (msg === 'EMPTY') return S.weatherErrorKind === 'empty' ? 'empty' : 'network';
    if (typeof navigator !== 'undefined' && navigator.onLine === false) return 'offline';
    if (S.weatherErrorKind === 'http') return 'error';
    if (S.weatherErrorKind === 'json') return 'error';
    if (msg.indexOf('HTTP ') === 0) { S.weatherErrorKind = 'http'; S.weatherErrorDetail = msg; return 'error'; }
    if (msg === 'JSON') return 'error';
    return 'error'; // 네트워크 실패도 기존과 같은 'error' 상태 · 문구만 다르게 분류
  }
  // 연결이 돌아오면 오프라인 상태였던 날씨를 자동으로 다시 시도한다
  window.addEventListener('online', () => {
    if (S.weatherStatus === 'offline' && S.city) {
      S.weatherErrorKind = '';
      fetchWeather(S.city);
      rb.toast('연결이 돌아왔어요 — 날씨를 다시 불러옵니다');
    }
  });

  function requestGeolocation() {
    const seq = ++S.geoSeq;
    if (!navigator.geolocation) {
      S.geoPending = false;
      selectCity('seoul', true);
      S.geoNote = '이 브라우저에서는 위치 기능을 쓸 수 없어 기본 도시 서울로 보여드려요. 남양주·구리는 지역 칩에서 고를 수 있어요.';
      renderWeatherCard();
      return;
    }
    S.geoPending = true;
    renderCityChips();
    rb.toast('현재 위치를 찾는 중이에요… 브라우저가 위치를 물으면 허용을 눌러 주세요');

    let settled = false;
    const onSuccess = (pos) => {
      if (settled || seq !== S.geoSeq) return;
      settled = true;
      clearTimeout(geoFailTimer);
      S.geoPending = false;
      const lat = Math.round(pos.coords.latitude * 10000) / 10000;
      const lon = Math.round(pos.coords.longitude * 10000) / 10000;
      S.city = { id: 'geo', name: '현재 위치', search: '', lat, lon };
      S.geoNote = '';
      savePrefs();
      renderCityChips();
      renderWeatherCard();
      fetchWeather(S.city);
    };
    const onFail = () => {
      if (settled || seq !== S.geoSeq) return;
      settled = true;
      clearTimeout(geoFailTimer);
      S.geoPending = false;
      selectCity('seoul', true);
      S.geoNote = '현재 위치를 허용하지 않아 기본 도시 서울로 보여드려요. 남양주·구리는 지역 칩에서 고를 수 있어요.';
      renderWeatherCard();
      rb.toast('현재 위치를 허용하지 않아 기본 도시 서울로 보여드려요');
    };
    // 브라우저가 위치 창을 띄우지 못하거나 응답이 없을 때를 대비한 자체 제한 시간
    const geoFailTimer = setTimeout(onFail, GEO_TIMEOUT_MS);
    try {
      navigator.geolocation.getCurrentPosition(onSuccess, onFail, { timeout: GEO_TIMEOUT_MS, maximumAge: 300000 });
    } catch (e) {
      onFail();
    }
  }

  function selectCity(id, quiet) {
    S.geoSeq += 1; // 대기 중인 위치 요청 무효화
    S.geoPending = false;
    const city = id === 'geo' ? null : CITIES.find((c) => c.id === id);
    if (!city) return;
    S.city = city;
    S.geoNote = '';
    savePrefs();
    renderCityChips();
    renderDateChips();
    renderWeatherCard();
    fetchWeather(city);
    if (!quiet) rb.toast(`${city.name} 날씨를 불러오는 중이에요…`);
  }

  // --------------------------------------------------------------------------
  // 칩 렌더 (지역 · 날짜 · 일정 · 동행)
  // --------------------------------------------------------------------------
  function chipBtn(group, id, main, sub, on) {
    return (
      `<button type="button" class="chip${on ? ' is-on' : ''}" data-${group}="${esc(id)}" aria-pressed="${on ? 'true' : 'false'}">` +
      `<span class="chip-k">${esc(main)}</span>${sub ? `<span class="chip-s">${esc(sub)}</span>` : ''}</button>`
    );
  }

  function renderCityChips() {
    const box = $('#cityChips');
    if (!box) return;
    const items = CITIES.map((c) => chipBtn('city', c.id, c.name, '', !!S.city && S.city.id === c.id));
    items.push(chipBtn('city', 'geo', '현재 위치', S.geoPending ? '찾는 중…' : '', !!S.city && S.city.id === 'geo'));
    box.innerHTML = items.join('');
  }

  function renderDateChips() {
    const box = $('#dateChips');
    if (!box) return;
    box.innerHTML = DATES.map((d) => chipBtn('date', d.id, d.name, dateLabelOf(dateStrFor(d.id)), S.dateOpt === d.id)).join('');
  }

  function renderSlotChips() {
    const box = $('#slotChips');
    if (!box) return;
    box.innerHTML = SLOTS.map((s) => chipBtn('slot', s.id, s.name, s.sub, S.slot === s.id)).join('');
  }

  function renderCompChips() {
    const box = $('#compChips');
    if (!box) return;
    box.innerHTML = COMPS.map((c) => chipBtn('comp', c.id, c.name, '', S.comp === c.id)).join('');
  }

  function renderChips() {
    renderCityChips();
    renderDateChips();
    renderSlotChips();
    renderCompChips();
  }

  // --------------------------------------------------------------------------
  // 코스 만들기
  // --------------------------------------------------------------------------
  function catOf(key) {
    return rb.getCat(key);
  }
  function brandAt(cat, idx) {
    const max = Math.min(2, cat.rankings.length - 1);
    return cat.rankings[Math.max(0, Math.min(idx, max))];
  }

  function makeCourse() {
    if (!canMake()) {
      if (!S.ready) rb.toast('측정 데이터를 불러오는 중이에요… 잠시만요');
      else rb.toast('날씨를 불러오거나 기온을 직접 고르면 코스를 만들 수 있어요');
      return;
    }
    const v = weatherView();
    if (!v) return;
    const row = COURSE_TABLE[v.mode] && COURSE_TABLE[v.mode][S.comp];
    const tpl = row && row[S.slot];
    if (!tpl) {
      rb.toast('이 조합의 코스 규칙을 찾지 못했어요');
      return;
    }
    // 실제 스냅샷에 있는 업종만 사용 (없으면 건너뛰고 다음 후보)
    const steps = [];
    tpl.forEach((catKey) => {
      if (catOf(catKey)) steps.push({ cat: catKey, idx: 0 });
    });
    if (steps.length < 3) {
      rb.toast('업종 데이터가 부족해 코스를 만들지 못했어요. 잠시 뒤 다시 시도해 주세요');
      return;
    }
    const dateStr = v.dateStr;
    const id = [dateStr, S.slot, S.comp, S.city.id, v.mode, steps.map((s) => s.cat).join('+')].join('|');
    const c = {
      id,
      ts: Date.now(),
      cityId: S.city.id,
      cityName: S.city.name,
      citySearch: S.city.search || '',
      dateOpt: S.dateOpt,
      dateStr,
      slot: S.slot,
      comp: S.comp,
      mode: v.mode,
      w: Object.assign({}, v),
      steps,
    };
    S.course = c;
    saveToArchive(c);
    rb.showScreen('screen-course');
    renderCourse();
    rb.toast('오늘 날씨에 맞는 3단계 코스를 만들었어요 · 보관함에 저장했습니다');
  }

  function courseTitle(c) {
    return `${dateLabelOf(c.dateStr)} ${slotOf(c.slot).name} 코스 · ${c.cityName} · ${compOf(c.comp).name}`;
  }

  function stepHtml(c, st, i) {
    const cat = catOf(st.cat);
    if (!cat) return '';
    const maxIdx = Math.min(2, cat.rankings.length - 1);
    const idx = Math.max(0, Math.min(Number(st.idx) || 0, maxIdx));
    const b = cat.rankings[idx];
    const nextIdx = idx >= maxIdx ? 0 : idx + 1;
    const nextBrand = cat.rankings[nextIdx];
    const week = rb.getState().week || '';
    const isPlace = PLACE_CATS.has(cat.key);
    const q = encodeURIComponent(`${b.name} ${c.citySearch || c.cityName}`);
    const maps = isPlace
      ? `<a class="map-link" href="https://map.naver.com/p/search/${q}" target="_blank" rel="noopener">네이버지도에서 찾기</a>` +
        `<a class="map-link" href="https://map.kakao.com/link/search/${q}" target="_blank" rel="noopener">카카오맵에서 찾기</a>`
      : `<span class="no-map">온라인·집에서 즐기는 업종이라 지도 링크는 붙이지 않았어요</span>`;
    const roles = ROLE_BY_SLOT[c.slot] || ROLE_BY_SLOT.evening;
    return `<li class="cstep" data-step="${i + 1}" data-cat="${esc(cat.key)}" data-brand-id="${esc(b.id)}" data-brand-rank="${b.rank}">
      <div class="cstep-no" aria-hidden="true">${NUM[i]}</div>
      <div class="cstep-body">
        <p class="cstep-role">${esc(roles[i])}</p>
        <h3 class="cstep-cat"><a href="cat/${esc(cat.key)}/index.html">${esc(cat.name_ko)}</a> <a class="cstep-catsrc" href="${esc(cat.url)}" target="_blank" rel="noopener">업종 원문 · GenRank.com</a></h3>
        <div class="cstep-brandrow">
          <span class="cstep-rank">AI 추천 ${b.rank}위</span>
          <a class="cstep-brand" href="brand/${esc(b.id)}/index.html">${esc(b.name)}</a>
          <span class="cstep-score">${rb.f2(b.score)}점</span>
          ${rb.bmButton(cat.key, b)}
        </div>
        <p class="cstep-note">${esc(CAT_NOTE[cat.key] || '')} — GenRank.com ${esc(cat.name_ko)} 업종 ${b.rank}위.</p>
        <p class="cstep-links">${maps}<a class="cstep-articles" href="${esc(b.url)}" target="_blank" rel="noopener">브랜드 원문</a><span class="cstep-src">출처: GenRank.com · 측정 주 ${esc(week)}</span></p>
        <p class="cstep-ctrl"><button class="btn-mini swap-btn" type="button" data-swap="${i}">다른 후보 보기 — ${esc(nextBrand.name)} (${nextBrand.rank}위)</button></p>
      </div>
    </li>`;
  }

  function renderCourse() {
    const c = S.course;
    const scr = $('#screen-course');
    if (!c || !scr) return;
    const M = MODES[c.mode];
    const week = rb.getState().week || '';
    const slot = slotOf(c.slot);
    const stepsHtml = c.steps.map((st, i) => stepHtml(c, st, i)).join('');
    const wxTag = c.w.manual
      ? '직접 고른 기온'
      : `Open-Meteo ${esc(c.w.isToday ? '지금 ' + String(c.w.curTime || '').replace('T', ' ') : '예보')}`;
    scr.innerHTML = `<div class="course-inner">
      <div class="course-top">
        <button class="btn btn-ghost btn-sm" type="button" data-act="planner-back">← 조건 바꿔 다시 만들기</button>
        <span class="course-saved" id="courseSavedNote">보관함에 자동 저장됨 · 이 브라우저</span>
      </div>
      <p class="course-kicker">오늘 날씨 × AI 추천 코스 · GenRank.com 측정 주 ${esc(week)} · ${wxTag}</p>
      <h2 class="course-title">${esc(courseTitle(c))}</h2>
      <p class="course-meta"><span class="wc-mode ${M.cls}">${M.name} · ${M.tag}</span> <span class="course-wxline">${esc(weatherSummary(c))}</span></p>
      <p class="course-why"><strong>왜 오늘 이 코스인가</strong> — ${esc(whySentence(c.w, c.slot, c.comp))}</p>
      <ol class="course-steps">
${stepsHtml}
      </ol>
      <div class="course-actions" role="group" aria-label="코스 저장·공유">
        <button class="btn btn-primary" id="btnIcs" type="button">캘린더 파일(.ics) 내려받기</button>
        <button class="btn btn-primary" id="btnShareCard" type="button">단톡방 공유 카드 PNG</button>
        <button class="btn btn-copy" id="btnCopyCourse" type="button">코스 문구 복사</button>
        <button class="btn btn-ghost" id="btnCourseBack" type="button" data-act="planner-back">← 조건 바꿔 다시 만들기</button>
      </div>
      <p class="course-actions-note">.ics는 Apple·Google·삼성 캘린더에서 바로 열립니다 — ${esc(c.dateStr)} ${pad2(slot.startH)}:${pad2(slot.startM)} 시작, ${slot.hours}시간 일정으로 3단계 코스와 GenRank 원문 URL이 들어갑니다. 공유 카드는 1080×1080 PNG로 저장됩니다. <b>코스 문구 복사</b>는 날짜·지역·날씨(일 최대 강수확률)·3단계 업종/브랜드/점수·지도/GenRank 원문 링크·배포 주소를 단톡방에 붙여넣을 텍스트로 클립보드에 복사합니다.</p>
      <div class="share-card-box" id="shareCardBox" hidden>
        <figure class="share-preview"><img id="shareCardImg" alt="단톡방에 보낼 공유 카드 미리보기 (1080×1080)" width="540" height="540"></figure>
        <div class="share-actions">
          <button class="btn btn-sm" id="btnShareDl" type="button">PNG 다시 내려받기</button>
          <p class="share-note">1080×1080 PNG · 한지·먹빛·금박·주홍 인장 · 출처: GenRank.com · 측정 주 ${esc(week)}</p>
        </div>
        <canvas id="shareCard" width="1080" height="1080" hidden></canvas>
      </div>
      <details class="ics-box" id="icsBox">
        <summary>.ics 캘린더 파일 내용 미리보기</summary>
        <pre id="icsPre"></pre>
      </details>
    </div>`;
    rb.syncBookmarkButtons();
    const png = drawShareCard(c);
    const img = $('#shareCardImg');
    if (img && png) img.src = png;
    const pre = $('#icsPre');
    if (pre) pre.textContent = buildIcs(c);
  }

  function swapCandidate(i) {
    const c = S.course;
    if (!c) return;
    const st = c.steps[i];
    const cat = catOf(st.cat);
    if (!cat) return;
    const maxIdx = Math.min(2, cat.rankings.length - 1);
    st.idx = (Math.max(0, Math.min(st.idx, maxIdx)) + 1) % (maxIdx + 1);
    saveToArchive(c);
    renderCourse();
    const b = brandAt(cat, st.idx);
    rb.toast(`${cat.name_ko} 후보를 ${b.name}(${b.rank}위 · ${rb.f2(b.score)}점)으로 바꿨어요`);
  }

  // --------------------------------------------------------------------------
  // .ics 캘린더 파일 (RFC 5545 · UTC 시각 · 75옥텟 줄바꿈)
  // --------------------------------------------------------------------------
  function icsEscape(s) {
    return String(s ?? '')
      .replace(/\\/g, '\\\\')
      .replace(/;/g, '\\;')
      .replace(/,/g, '\\,')
      .replace(/\r?\n/g, '\\n');
  }
  function icsFold(line) {
    const enc = new TextEncoder();
    const out = [];
    let cur = '';
    let bytes = 0;
    for (const ch of String(line)) {
      const b = enc.encode(ch).length;
      const limit = out.length === 0 ? 75 : 74;
      if (bytes + b > limit) {
        out.push(cur);
        cur = ch;
        bytes = b;
      } else {
        cur += ch;
        bytes += b;
      }
    }
    out.push(cur);
    return out.map((l, i) => (i === 0 ? l : ' ' + l)).join('\r\n');
  }
  function icsDateTimeUTC(dt) {
    return dt.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z');
  }
  function buildIcs(c) {
    const slot = slotOf(c.slot);
    const [y, m, d] = c.dateStr.split('-').map(Number);
    const startUtc = new Date(Date.UTC(y, m - 1, d, slot.startH, slot.startM, 0) - 9 * 3600 * 1000);
    const endUtc = new Date(startUtc.getTime() + slot.hours * 3600 * 1000);
    const week = rb.getState().week || '';
    const stepLines = c.steps.map((st, i) => {
      const cat = catOf(st.cat);
      const b = cat ? brandAt(cat, st.idx) : null;
      return cat && b
        ? `${i + 1}. ${cat.name_ko} — ${b.name} (GenRank ${b.rank}위 · ${rb.f2(b.score)}점)\n   업종 ${cat.url}\n   브랜드 ${b.url}`
        : '';
    });
    const desc = [
      whySentence(c.w, c.slot, c.comp),
      '',
      ...stepLines,
      '',
      `날씨: ${weatherSummary(c)}`,
      `출처: GenRank.com · 측정 주 ${week} · 온닮이 랭크 대전 ${VERSION}`,
      `${SITE}/`,
    ].join('\n');
    const summary = `${slotOf(c.slot).name} 코스 · ${c.cityName} — ${c.steps
      .map((st) => {
        const cat = catOf(st.cat);
        return cat ? cat.name_ko : '';
      })
      .filter(Boolean)
      .join(' → ')}`;
    const lines = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      `PRODID:-//ondarmi-rank-battle//${VERSION}//KO`,
      'CALSCALE:GREGORIAN',
      'METHOD:PUBLISH',
      'BEGIN:VEVENT',
      `UID:ondarmi-course-${icsDateTimeUTC(new Date(c.ts || Date.now()))}-${c.cityId}@startupinsight108-pixel.github.io`,
      `DTSTAMP:${icsDateTimeUTC(new Date(c.ts || Date.now()))}`,
      `DTSTART:${icsDateTimeUTC(startUtc)}`,
      `DTEND:${icsDateTimeUTC(endUtc)}`,
      `SUMMARY:${icsEscape(summary)}`,
      `LOCATION:${icsEscape(c.cityName)}`,
      `DESCRIPTION:${icsEscape(desc)}`,
      `URL:${SITE}/`,
      'BEGIN:VALARM',
      'ACTION:DISPLAY',
      'DESCRIPTION:오늘의 AI 추천 코스 3단계',
      'TRIGGER:-PT30M',
      'END:VALARM',
      'END:VEVENT',
      'END:VCALENDAR',
    ];
    return lines.map(icsFold).join('\r\n') + '\r\n';
  }

  // --------------------------------------------------------------------------
  // 다운로드 도우미
  // --------------------------------------------------------------------------
  function downloadBlob(name, blob) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      try {
        a.remove();
      } catch (e) {
        /* noop */
      }
      try {
        URL.revokeObjectURL(url);
      } catch (e) {
        /* noop */
      }
    }, 1500);
  }
  function dataUrlToBlob(dataUrl) {
    const parts = String(dataUrl).split(',');
    const mime = (parts[0].match(/:(.*?);/) || [])[1] || 'image/png';
    const bin = atob(parts[1] || '');
    const u8 = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
    return new Blob([u8], { type: mime });
  }

  function downloadIcs() {
    const c = S.course;
    if (!c) return;
    const text = buildIcs(c);
    const blob = new Blob([text], { type: 'text/calendar;charset=utf-8' });
    downloadBlob(`ondarmi-course-${c.dateStr.replace(/-/g, '')}.ics`, blob);
    rb.toast('.ics 캘린더 파일을 내려받았어요 — 열면 3단계 코스가 일정으로 들어갑니다');
  }

  function downloadShareCard() {
    const c = S.course;
    if (!c) return;
    const cv = $('#shareCard');
    if (!cv) return;
    let url = '';
    try {
      url = cv.toDataURL('image/png');
    } catch (e) {
      url = '';
    }
    if (!url) {
      rb.toast('공유 카드를 만들지 못했어요. 다시 시도해 주세요');
      return;
    }
    downloadBlob(`ondarmi-course-card-${c.dateStr.replace(/-/g, '')}.png`, dataUrlToBlob(url));
    const box = $('#shareCardBox');
    if (box) box.hidden = false;
    const img = $('#shareCardImg');
    if (img) img.src = url;
    rb.toast('단톡방 공유 카드(1080×1080 PNG)를 내려받았어요');
  }

  // --------------------------------------------------------------------------
  // 코스 문구 복사 (v3.1) — 단톡방 붙여넣기용 텍스트 + 클립보드 API / fallback
  // --------------------------------------------------------------------------
  function courseShareText(c) {
    const week = rb.getState().week || '';
    const slot = slotOf(c.slot);
    const lines = [];
    lines.push(`[${dateLabelOf(c.dateStr)} ${slot.name} 코스 · ${c.cityName} · ${compOf(c.comp).name}]`);
    lines.push(`날씨: ${weatherSummary(c)}`);
    lines.push(whySentence(c.w, c.slot, c.comp));
    lines.push('');
    c.steps.forEach((st, i) => {
      const cat = catOf(st.cat);
      if (!cat) return;
      const b = brandAt(cat, st.idx);
      lines.push(`${i + 1}. ${cat.name_ko} — ${b.name} (AI 추천 ${b.rank}위 · ${rb.f2(b.score)}점)`);
      if (PLACE_CATS.has(cat.key)) {
        const q = encodeURIComponent(`${b.name} ${c.citySearch || c.cityName}`);
        lines.push(`   지도: https://map.naver.com/p/search/${q} · https://map.kakao.com/link/search/${q}`);
      } else {
        lines.push('   지도: 온라인·집에서 즐기는 업종이라 지도 링크 없음');
      }
      lines.push(`   업종 원문: ${cat.url}`);
      lines.push(`   브랜드 원문: ${b.url}`);
    });
    lines.push('');
    lines.push(`출처: GenRank.com · 측정 주 ${week}`);
    lines.push(`온닮이 랭크 대전 ${VERSION} · 날씨가 뒤집는 AI 추천 판도`);
    lines.push(`${SITE}/`);
    return lines.join('\n');
  }

  let copyResetTimer = 0;
  let currentWfi = null; // v3.4 WFI 시뮬레이터 현재 상태 (renderWfi 가 채운다)

  function copyTextFallback(text) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.top = '-9999px';
    ta.style.left = '-9999px';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    let ok = false;
    try {
      ta.focus();
      ta.select();
      ta.setSelectionRange(0, text.length);
      ok = document.execCommand('copy');
    } catch (e) {
      ok = false;
    }
    try {
      ta.remove();
    } catch (e) {
      /* noop */
    }
    return ok;
  }

  function copyCourseText() {
    const c = S.course;
    if (!c) return;
    const text = courseShareText(c);
    const finish = (ok) => {
      if (!ok) {
        rb.toast('복사하지 못했어요. 코스 문구를 길게 눌러 직접 복사해 주세요');
        return;
      }
      const btn = $('#btnCopyCourse');
      if (btn) {
        btn.textContent = '복사됨 ✓';
        btn.classList.add('is-copied');
      }
      rb.toast('코스 문구를 복사했어요 — 단톡방에 붙여넣어 보세요');
      clearTimeout(copyResetTimer);
      copyResetTimer = setTimeout(() => {
        const cur = $('#btnCopyCourse');
        if (cur) {
          cur.textContent = '코스 문구 복사';
          cur.classList.remove('is-copied');
        }
      }, 2000);
    };
    const clip = navigator.clipboard;
    if (clip && typeof clip.writeText === 'function') {
      clip.writeText(text).then(() => finish(true)).catch(() => finish(copyTextFallback(text)));
    } else {
      finish(copyTextFallback(text));
    }
  }

  // --------------------------------------------------------------------------
  // 단톡방 공유 카드 PNG — 1080×1080 한지·먹빛·금박·주홍 인장
  // --------------------------------------------------------------------------
  function roundRectPath(ctx, x, y, w, h, r) {
    if (typeof ctx.roundRect === 'function') {
      ctx.beginPath();
      ctx.roundRect(x, y, w, h, r);
      return;
    }
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function fitFont(ctx, text, maxW, size, weight, family) {
    let s = size;
    while (s > 16) {
      ctx.font = `${weight} ${s}px ${family}`;
      if (ctx.measureText(text).width <= maxW) break;
      s -= 2;
    }
    return s;
  }

  function drawShareCard(c) {
    const cv = $('#shareCard');
    if (!cv || !cv.getContext) return '';
    const ctx = cv.getContext('2d');
    const W = 1080;
    const H = 1080;
    const INK = '#1c1813';
    const HANJI = '#f6efe2';
    const GOLD = '#c99c4e';
    const CRIMSON = '#a63429';
    const MUTED = '#6a583c';
    const SERIF = '"Noto Serif CJK KR", "Noto Serif KR", "Nanum Myeongjo", Batang, serif';
    const SANS = '"Noto Sans CJK KR", "Noto Sans KR", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif';
    const week = rb.getState().week || '';
    const method = rb.getState().method || '';

    ctx.clearRect(0, 0, W, H);
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, '#f9f3e7');
    g.addColorStop(1, '#eee2c9');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
    // 한지 결
    ctx.strokeStyle = 'rgba(106, 88, 60, 0.055)';
    ctx.lineWidth = 1;
    for (let y = 12; y < H; y += 12) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(W, y);
      ctx.stroke();
    }
    // 금박 이중 테두리
    ctx.strokeStyle = GOLD;
    ctx.lineWidth = 5;
    ctx.strokeRect(30, 30, W - 60, H - 60);
    ctx.strokeStyle = 'rgba(166, 52, 41, .55)';
    ctx.lineWidth = 2;
    ctx.strokeRect(46, 46, W - 92, H - 92);

    ctx.textBaseline = 'top';
    ctx.textAlign = 'left';
    ctx.fillStyle = MUTED;
    ctx.font = `600 26px ${SANS}`;
    ctx.fillText(`온닮이 랭크 대전 ${VERSION} · 날씨가 뒤집는 AI 추천 판도`, 88, 88);

    const M = MODES[c.mode];
    ctx.font = `800 26px ${SANS}`;
    const tag = `${M.name} · ${M.tag}`;
    const tw = ctx.measureText(tag).width + 36;
    ctx.fillStyle = CRIMSON;
    roundRectPath(ctx, W - 88 - tw, 82, tw, 48, 6);
    ctx.fill();
    ctx.fillStyle = HANJI;
    ctx.fillText(tag, W - 88 - tw + 18, 91);

    const title = `${dateLabelOf(c.dateStr)} ${slotOf(c.slot).name} 코스 · ${c.cityName}`;
    fitFont(ctx, title, W - 176, 66, 900, SERIF);
    ctx.fillStyle = INK;
    ctx.fillText(title, 88, 136);

    const wline = `${compOf(c.comp).name} · ${weatherSummary(c)}`;
    ctx.fillStyle = '#4a3a25';
    fitFont(ctx, wline, W - 176, 29, 600, SANS);
    ctx.fillText(wline, 88, 224);

    ctx.strokeStyle = GOLD;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(88, 280);
    ctx.lineTo(W - 88, 280);
    ctx.stroke();

    const top = 314;
    const rowH = 164;
    c.steps.forEach((st, i) => {
      const cat = catOf(st.cat);
      if (!cat) return;
      const b = brandAt(cat, st.idx);
      const y = top + i * (rowH + 14);
      ctx.fillStyle = 'rgba(201, 156, 78, .16)';
      roundRectPath(ctx, 88, y, W - 176, rowH, 12);
      ctx.fill();
      ctx.strokeStyle = 'rgba(201, 156, 78, .6)';
      ctx.lineWidth = 1.5;
      roundRectPath(ctx, 88, y, W - 176, rowH, 12);
      ctx.stroke();
      // 번호 인장
      ctx.fillStyle = CRIMSON;
      ctx.beginPath();
      ctx.arc(158, y + rowH / 2, 42, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = HANJI;
      ctx.font = `900 44px ${SERIF}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(NUM[i], 158, y + rowH / 2 + 2);
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      // 업종
      ctx.fillStyle = MUTED;
      ctx.font = `600 26px ${SANS}`;
      ctx.fillText(`${i + 1}단계 · ${cat.name_ko}`, 224, y + 18);
      // 브랜드
      fitFont(ctx, b.name, W - 176 - 136 - 250, 54, 900, SERIF);
      ctx.fillStyle = INK;
      ctx.fillText(b.name, 224, y + 56);
      // 순위·점수
      ctx.textAlign = 'right';
      ctx.fillStyle = CRIMSON;
      ctx.font = `800 27px ${SANS}`;
      ctx.fillText(`AI 추천 ${b.rank}위`, W - 116, y + 34);
      ctx.fillStyle = INK;
      ctx.font = `800 36px ${SANS}`;
      ctx.fillText(`${rb.f2(b.score)}점`, W - 116, y + 76);
      ctx.textAlign = 'left';
    });

    ctx.strokeStyle = GOLD;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(88, 866);
    ctx.lineTo(W - 88, 866);
    ctx.stroke();
    ctx.fillStyle = '#4a3a25';
    ctx.font = `700 29px ${SANS}`;
    ctx.fillText(`출처: GenRank.com · 측정 주 ${week} (방법론 v${method})`, 88, 888);
    ctx.fillStyle = MUTED;
    ctx.font = `500 21px ${SANS}`;
    ctx.fillText('GenRank.com AI 추천 랭킹 실데이터 × Open-Meteo 날씨 · 지어낸 수치 없음', 88, 932);
    ctx.fillText('제작 존킴(Johnkim) · startupinsight108-pixel.github.io/ondarmi-rank-battle', 88, 968);

    // 주홍 인장
    ctx.save();
    ctx.translate(W - 148, H - 148);
    ctx.rotate(-0.06);
    ctx.strokeStyle = CRIMSON;
    ctx.lineWidth = 5;
    ctx.fillStyle = 'rgba(166, 52, 41, .08)';
    roundRectPath(ctx, -52, -52, 104, 104, 10);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = CRIMSON;
    ctx.font = `900 40px ${SERIF}`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('推', 0, -21);
    ctx.fillText('薦', 0, 23);
    ctx.restore();

    try {
      return cv.toDataURL('image/png');
    } catch (e) {
      return '';
    }
  }

  // --------------------------------------------------------------------------
  // 코스 보관함 (localStorage · 최근 12개)
  // --------------------------------------------------------------------------
  function archiveRecord(c) {
    return {
      id: c.id,
      ts: c.ts,
      cityId: c.cityId,
      cityName: c.cityName,
      citySearch: c.citySearch || '',
      dateOpt: c.dateOpt,
      dateStr: c.dateStr,
      slot: c.slot,
      comp: c.comp,
      mode: c.mode,
      w: c.w,
      steps: c.steps.map((s) => ({ cat: s.cat, idx: s.idx })),
    };
  }

  function saveToArchive(c) {
    const rec = archiveRecord(c);
    const i = S.archive.findIndex((x) => x.id === c.id);
    if (i >= 0) S.archive.splice(i, 1);
    S.archive.unshift(rec);
    if (S.archive.length > ARCHIVE_MAX) S.archive.length = ARCHIVE_MAX;
    persistArchive();
    renderArchive();
  }

  function renderArchive() {
    const box = $('#courseArchive');
    if (!box) return;
    if (!S.archive.length) {
      box.innerHTML =
        '<p class="archive-empty">아직 만든 코스가 없어요. 위 <b>30초 코스 만들기</b>를 누르면 날씨·날짜·동행별로 만든 코스가 여기에 쌓이고, 날씨가 바뀐 뒤에도 다시 열어볼 수 있습니다.</p>';
      return;
    }
    const items = S.archive
      .map((c) => {
        const M = MODES[c.mode] || MODES.mild;
        const names = c.steps
          .map((st) => {
            const cat = catOf(st.cat);
            return cat ? cat.name_ko : '';
          })
          .filter(Boolean)
          .join(' → ');
        const wx = c.w && c.w.manual ? `직접 고른 ${c.w.temp}°C` : c.w && c.w.isToday ? `지금 ${c.w.curTemp}°C · ${c.w.cond} · 강수확률 ${c.w.pop}% (일\u00a0최대)` : `최저 ${c.w.tmin}°C / 최고 ${c.w.tmax}°C · ${c.w.cond}`;
        return `<li class="archive-li"><button class="archive-item" type="button" data-act="course-open" data-course-id="${esc(c.id)}">
          <span class="ai-top"><span class="ai-date">${esc(dateLabelOf(c.dateStr))} ${esc(slotOf(c.slot).name)}</span><span class="ai-city">${esc(c.cityName)}</span><span class="wc-mode ${M.cls}">${esc(M.name)}</span><span class="ai-comp">${esc(compOf(c.comp).name)}</span></span>
          <span class="ai-steps">${esc(names)}</span>
          <span class="ai-meta">${esc(wx)}</span>
        </button></li>`;
      })
      .join('');
    box.innerHTML = `<ol class="archive-list">${items}</ol>
      <p class="archive-foot"><span class="archive-count">보관함 ${S.archive.length}개 (최근 ${ARCHIVE_MAX}개 · 이 브라우저에만 저장)</span> <button class="link-btn" type="button" data-act="archive-clear">보관함 비우기</button></p>`;
  }

  function openSaved(id) {
    const rec = S.archive.find((x) => x.id === id);
    if (!rec) return;
    S.course = JSON.parse(JSON.stringify(rec));
    rb.showScreen('screen-course');
    renderCourse();
  }

  // --------------------------------------------------------------------------
  // 내비게이션 · 이벤트
  // --------------------------------------------------------------------------
  function gotoSection(id) {
    rb.showScreen('screen-title');
    if (id === 'planner') {
      window.scrollTo(0, 0);
      return;
    }
    const el = document.getElementById(id);
    if (el) {
      const top = Math.max(0, el.getBoundingClientRect().top + window.scrollY - 62);
      try {
        window.scrollTo({ top, behavior: 'instant' });
      } catch (e) {
        window.scrollTo(0, top);
      }
    }
  }

  document.addEventListener('click', (e) => {
    const nav = e.target.closest('.subnav a[data-goto]');
    if (nav) {
      e.preventDefault();
      $$('.subnav a[data-goto]').forEach((a) => a.classList.toggle('is-on', a === nav));
      gotoSection(nav.dataset.goto);
      return;
    }
    const cityBtn = e.target.closest('#cityChips [data-city]');
    if (cityBtn) {
      if (cityBtn.dataset.city === 'geo') requestGeolocation();
      else selectCity(cityBtn.dataset.city);
      return;
    }
    // v3.4 WFI 모드 전환 버튼 — 1클릭으로 전후 비교를 다시 그린다
    const wfiModeBtn = e.target.closest('#wfiModes [data-wfi-mode]');
    if (wfiModeBtn) {
      const m = wfiModeBtn.dataset.wfiMode;
      if (m && MODES[m]) {
        S.wfiMode = m;
        renderWfi();
        renderWeatherCard();
      }
      return;
    }
    if (e.target.closest('#wfiShare')) {
      wfiShareCard();
      return;
    }
    if (e.target.closest('#wfiIcs')) {
      wfiDownloadIcs();
      return;
    }
    if (e.target.closest('#wfiFav')) {
      toggleWfiFav();
      return;
    }
    const dateBtn = e.target.closest('#dateChips [data-date]');
    if (dateBtn) {
      S.dateOpt = dateBtn.dataset.date;
      savePrefs();
      renderDateChips();
      renderWeatherCard();
      return;
    }
    const slotBtn = e.target.closest('#slotChips [data-slot]');
    if (slotBtn) {
      S.slot = slotBtn.dataset.slot;
      savePrefs();
      renderSlotChips();
      renderWfi();
      renderWeatherCard();
      return;
    }
    const compBtn = e.target.closest('#compChips [data-comp]');
    if (compBtn) {
      S.comp = compBtn.dataset.comp;
      savePrefs();
      renderCompChips();
      renderWfi();
      renderWeatherCard();
      return;
    }
    if (e.target.closest('#dcLiveBtn')) {
      e.preventDefault();
      rb.showScreen('screen-title', true);
      fetchWeather(S.city);
      const pl = $('#planner');
      if (pl) {
        const top = Math.max(0, pl.getBoundingClientRect().top + window.scrollY - 62);
        try {
          window.scrollTo({ top, behavior: 'smooth' });
        } catch (err) {
          window.scrollTo(0, top);
        }
      }
      rb.toast('실시간 날씨를 다시 불러오고 있어요…');
      return;
    }
    if (e.target.closest('#btnMakeCourse')) {
      makeCourse();
      return;
    }
    const swapBtn = e.target.closest('[data-swap]');
    if (swapBtn) {
      swapCandidate(Number(swapBtn.dataset.swap));
      return;
    }
    if (e.target.closest('#btnIcs')) {
      downloadIcs();
      return;
    }
    if (e.target.closest('#btnShareCard') || e.target.closest('#btnShareDl')) {
      downloadShareCard();
      return;
    }
    if (e.target.closest('#btnCopyCourse')) {
      copyCourseText();
      return;
    }
    const actEl = e.target.closest('[data-act]');
    if (!actEl) return;
    const act = actEl.dataset.act;
    if (act === 'planner-back') {
      rb.showScreen('screen-title');
      window.scrollTo(0, 0);
    } else if (act === 'weather-retry') {
      S.wfiMode = null; // 실제 날씨로 돌아가면 WFI도 기본 비교로
      fetchWeather(S.city);
      rb.toast('날씨를 다시 불러오고 있어요…');
    } else if (act === 'wfi-fav-open') {
      openWfiFav(actEl.dataset.favId);
    } else if (act === 'wfi-fav-clear') {
      S.wfiFavs = [];
      saveWfiFavs();
      renderWfi();
      rb.toast('즐겨찾기한 시나리오를 비웠어요');
    } else if (act === 'course-open') {
      openSaved(actEl.dataset.courseId);
    } else if (act === 'archive-clear') {
      S.archive = [];
      persistArchive();
      renderArchive();
      rb.toast('코스 보관함을 비웠어요');
    }
  });

  document.addEventListener('input', (e) => {
    if (e.target && e.target.id === 'manualTemp') {
      S.manual.temp = Number(e.target.value);
      const out = $('#manualTempOut');
      if (out) out.textContent = `${S.manual.temp}°C`;
      if (['error', 'timeout', 'empty', 'offline'].includes(S.weatherStatus)) S.weatherStatus = 'manual';
      renderWeatherCard();
    }
  });
  document.addEventListener('change', (e) => {
    if (e.target && e.target.id === 'manualWet') {
      S.manual.wet = !!e.target.checked;
      if (['error', 'timeout', 'empty', 'offline'].includes(S.weatherStatus)) S.weatherStatus = 'manual';
      renderWeatherCard();
    }
  });

  // --------------------------------------------------------------------------
  // 부트
  // --------------------------------------------------------------------------
  function initPlanner() {
    S.prefs = loadPrefs();
    S.archive = loadArchive();
    S.wfiFavs = loadWfiFavs();
    S.dateOpt = DATES.some((d) => d.id === S.prefs.dateOpt) ? S.prefs.dateOpt : 'today';
    S.slot = SLOTS.some((s) => s.id === S.prefs.slot) ? S.prefs.slot : defaultSlot();
    S.comp = COMPS.some((c) => c.id === S.prefs.comp) ? S.prefs.comp : 'duo';
    S.city = CITIES.find((c) => c.id === S.prefs.cityId) || CITIES[0];

    captureDcStatic();
    renderChips();
    renderArchive();
    renderWeatherCard();
    renderWfi();
    fetchWeather(S.city);

    rb.onReady(() => {
      S.ready = true;
      renderArchive();
      renderWfi();
      renderWeatherCard();
      rb.syncBookmarkButtons();
    });

    // 외부에서 검증할 수 있도록 현재 상태 읽기 전용 핸들 (데이터는 읽기만)
    window.OndarmiPlanner = {
      getState: () => ({
        ready: S.ready,
        city: S.city,
        dateOpt: S.dateOpt,
        slot: S.slot,
        comp: S.comp,
        weatherStatus: S.weatherStatus,
        weather: S.weather,
        course: S.course,
        archive: S.archive,
      }),
      weatherView,
      getWfi: () => currentWfi,
      buildIcs: () => (S.course ? buildIcs(S.course) : ''),
      courseShareText: () => (S.course ? courseShareText(S.course) : ''),
      COURSE_TABLE,
      MODES,
      CITIES,
    };
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initPlanner);
  else initPlanner();
})();
