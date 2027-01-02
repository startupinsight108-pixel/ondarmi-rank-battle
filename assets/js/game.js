/* ==========================================================================
   온닮이 랭크 대전 v3.4 · game.js (v2.0 판도 엔진 + v3 플래너·정적 기본 코스·판도 역전 지수 연동 API)
   - 모든 카드·점수·순위는 data/genrank_snapshot.json (GenRank.com API v2 실응답)에서만 읽는다.
   - 격차·점유율·판정·변동·추격 난이도는 data/insights.json (같은 응답에서 자동 계산)을 그대로 읽는다.
   - 새 수치를 지어내는 코드는 없다.
   ========================================================================== */
(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) =>
    String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const f2 = (n) => {
    // 소수 셋째 자리에서 half-up (정적 페이지의 Python 빌드와 같은 규칙)
    const v = Math.round((Number(n) + 1e-9) * 100) / 100;
    return v.toLocaleString('ko-KR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };
  const i18n = (n) => Number(n).toLocaleString('ko-KR');
  const shuffle = (arr) => {
    const a = arr.slice();
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  };

  const SITE = 'https://startupinsight108-pixel.github.io/ondarmi-rank-battle';
  const NUM = ['一', '二', '三'];
  const VERSION = 'v3.4';
  const GAUGE_MAX = 50;
  const LOAD_TIMEOUT_MS = 8000;
  const LOAD_SLOW_MS = 4000;
  const STORE_BM = 'ondarmi-rank-battle:v2:bookmarks';
  const STORE_STAMP = 'ondarmi-rank-battle:v2:stamps';
  const STORE_WATCH = 'ondarmi-rank-battle:v2:watched-categories';

  const TACTICS = {
    attack: {
      id: 'attack',
      name: '기세 몰기',
      winMul: 1.5,
      loseMul: 1.25,
      keepStreak: false,
      desc: '이기면 데미지 <b>×1.5</b> · 지면 피해 <b>×1.25</b>',
    },
    defend: {
      id: 'defend',
      name: '방어 예측',
      winMul: 0.8,
      loseMul: 0.5,
      keepStreak: true,
      desc: '이기면 데미지 <b>×0.8</b> · 지면 피해 <b>×0.5</b> · 져도 <b>연승 유지</b>',
    },
  };

  // 수호전 별호 등급 (높은 순)
  const GRADES = [
    { min: 5, hp: 60, tier: '천강성', hanja: '天', title: '급시우(及時雨)', desc: '5전 전승에 남은 체력 60 이상 — AI 6곳의 마음을 전부 꿰뚫은 호걸.' },
    { min: 5, tier: '천강성', hanja: '天', title: '입운룡(入雲龍)', desc: '5전 전승 — 한 판도 내주지 않은 완벽한 대장.' },
    { min: 4, tier: '천강성', hanja: '天', title: '지다성(智多星)', desc: '4승 — 전술과 카드 선택이 빛났습니다.' },
    { min: 3, tier: '천강성', hanja: '天', title: '표자두(豹子頭)', desc: '3승 — 마지막 한 수가 아쉬웠습니다.' },
    { min: 2, tier: '지살성', hanja: '地', title: '병대충(病大蟲)', desc: '2승 — 다음 판엔 연승 콤보를 노려 보세요.' },
    { min: 0, tier: '지살성', hanja: '地', title: '금모호(金毛虎)', desc: '첫 판은 운이 나빴을 뿐. 다시 도전해 보세요.' },
  ];

  const state = {
    data: null,
    ins: null,
    cats: [],
    byKey: new Map(),
    insByKey: new Map(),
    week: '',
    prevWeek: '',
    method: '',
    fetchedDate: '',
    loading: false,
  };

  let battle = null;
  let duel = null;
  let lastResult = null;

  // v3.0 플래너(planner.js)가 측정 데이터 준비 완료를 기다리는 콜백
  const readySubs = [];
  function flushReady() {
    const subs = readySubs.splice(0);
    subs.forEach((cb) => {
      try {
        cb();
      } catch (e) {
        console.error(e);
      }
    });
  }
  function onReady(cb) {
    if (state.data) {
      try {
        cb();
      } catch (e) {
        console.error(e);
      }
    } else {
      readySubs.push(cb);
    }
  }

  // ------------------------------------------------------------------------
  // 로컬 저장소 (북마크 · 주간 점검 스탬프) — 실패해도 화면은 계속 동작
  // ------------------------------------------------------------------------
  function storeGet(key, fallback) {
    try {
      const raw = window.localStorage.getItem(key);
      if (!raw) return fallback;
      const v = JSON.parse(raw);
      return v == null ? fallback : v;
    } catch (e) {
      return fallback;
    }
  }
  function storeSet(key, value) {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch (e) {
      return false;
    }
  }

  let bookmarks = storeGet(STORE_BM, []);
  let stamps = storeGet(STORE_STAMP, []);
  let watches = storeGet(STORE_WATCH, []);
  if (!Array.isArray(bookmarks)) bookmarks = [];
  if (!Array.isArray(stamps)) stamps = [];
  if (!Array.isArray(watches)) watches = [];
  bookmarks = bookmarks.filter((b) => b && typeof b.cat === 'string' && typeof b.id === 'string');
  stamps = stamps.filter((s) => typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s));
  watches = watches.filter((w) => typeof w === 'string');

  const isWatched = (catKey) => watches.includes(catKey);
  function toggleWatch(catKey) {
    const cat = getCat(catKey);
    if (!cat) return;
    const i = watches.indexOf(catKey);
    if (i >= 0) {
      watches.splice(i, 1);
      toast(`관심 업종에서 뺐어요 — ${cat.name_ko}`);
    } else {
      watches.push(catKey);
      toast(`관심 업종으로 저장했어요 — ${cat.name_ko} · 홈의 '내 브랜드 북마크' 맨 위에 고정됩니다`);
    }
    storeSet(STORE_WATCH, watches);
    $$('.watch-btn').forEach((btn) => {
      if (btn.dataset.watchCat !== catKey) return;
      const on = isWatched(catKey);
      btn.classList.toggle('is-on', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      const txt = $('.watch-txt', btn);
      if (txt) txt.textContent = on ? '관심 업종 저장됨 · 해제' : '이 업종을 관심 업종으로 저장';
    });
    syncBookmarkButtons();
    renderBookmarks();
    renderMyBar();
  }
  function watchButton(catKey) {
    const on = isWatched(catKey);
    return `<button class="watch-btn ${on ? 'is-on' : ''}" type="button" data-watch-cat="${esc(catKey)}" aria-pressed="${on ? 'true' : 'false'}"><span class="watch-box" aria-hidden="true"></span><span class="watch-txt">${on ? '관심 업종 저장됨 · 해제' : '이 업종을 관심 업종으로 저장'}</span></button>`;
  }

  const bmKey = (cat, id) => cat + '|' + id;
  const isBookmarked = (cat, id) => bookmarks.some((b) => b.cat === cat && b.id === id);
  const getCat = (key) => state.byKey.get(key);
  const getIns = (key) => state.insByKey.get(key);

  function findBrand(catKey, id) {
    const cat = getCat(catKey);
    if (!cat) return null;
    const brand = cat.rankings.find((r) => r.id === id);
    return brand ? { cat, brand } : null;
  }

  function toast(msg) {
    const el = $('#toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => {
      el.hidden = true;
    }, 2800);
  }

  function toggleBookmark(catKey, id, name, score) {
    const key = bmKey(catKey, id);
    const idx = bookmarks.findIndex((b) => b.k === key);
    let on;
    if (idx >= 0) {
      bookmarks.splice(idx, 1);
      on = false;
      toast(`북마크에서 뺐어요 — ${name}`);
    } else {
      bookmarks.push({ k: key, cat: catKey, id, name, score: Number(score), week: state.week, savedAt: new Date().toISOString().slice(0, 10) });
      on = true;
      toast(`내 브랜드 북마크에 저장했어요 — ${name} · 홈의 '내 브랜드 북마크'에서 다음 주 변화를 확인`);
    }
    storeSet(STORE_BM, bookmarks);
    syncBookmarkButtons();
    renderBookmarks();
    renderMyBar();
    return on;
  }

  function syncBookmarkButtons() {
    $$('.bm-btn').forEach((btn) => {
      const on = isBookmarked(btn.dataset.bmCat, btn.dataset.bmId);
      btn.classList.toggle('is-on', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      const txt = $('.bm-txt', btn);
      if (txt) txt.textContent = on ? '북마크됨 · 해제' : '내 브랜드 북마크';
    });
  }

  function bmButton(catKey, r) {
    return (
      `<button class="bm-btn" type="button" data-bm-cat="${esc(catKey)}" data-bm-id="${esc(r.id)}" ` +
      `data-bm-name="${esc(r.name)}" data-bm-score="${esc(r.score)}" aria-pressed="false">` +
      `<span class="bm-box" aria-hidden="true"></span><span class="bm-txt">내 브랜드 북마크</span></button>`
    );
  }

  function dateShift(week, deltaDays) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(week || '');
    if (!m) return week;
    const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]) + deltaDays));
    return d.toISOString().slice(0, 10);
  }
  function shortWeek(week) {
    const m = /^\d{4}-(\d{2})-(\d{2})$/.exec(week || '');
    return m ? `${Number(m[1])}/${Number(m[2])}` : week;
  }

  function computeStreak() {
    if (!state.week || !stamps.includes(state.week)) return 0;
    let n = 0;
    let w = state.week;
    while (stamps.includes(w) && n < 60) {
      n += 1;
      w = dateShift(w, -7);
    }
    return n;
  }

  function markStamp(reason, quiet) {
    if (!state.week) return;
    if (stamps.includes(state.week)) {
      renderStamp();
      renderMyBar();
      return;
    }
    stamps.push(state.week);
    stamps.sort();
    storeSet(STORE_STAMP, stamps);
    renderStamp();
    renderMyBar();
    if (!quiet) {
      const reasonTxt = reason ? ` (${reason})` : '';
      toast(`이번 주 점검 스탬프를 찍었어요 — 연속 ${computeStreak()}주${reasonTxt}`);
    }
  }

  function renderMyBar() {
    const cnt = $('#myBookmarkCount');
    if (cnt) cnt.textContent = String(bookmarks.length);
    const st = $('#myStampShort');
    if (st) {
      const has = state.week && stamps.includes(state.week);
      st.textContent = has ? `이번 주 확인 ✓ · 연속 ${computeStreak()}주` : '이번 주 –';
    }
  }

  function renderStamp() {
    const box = $('#stampBox');
    if (!box) return;
    const has = state.week && stamps.includes(state.week);
    const streak = computeStreak();
    const chips = [];
    for (let i = 0; i < 6; i++) {
      const w = dateShift(state.week, -7 * i);
      const on = stamps.includes(w);
      chips.push(`<li class="stamp-week ${on ? 'is-on' : ''} ${i === 0 ? 'is-now' : ''}"><span class="sw-date">${esc(shortWeek(w))}</span><span class="sw-mark">${on ? '찍음' : i === 0 ? '이번 주' : '–'}</span></li>`);
    }
    box.innerHTML = `
      <div class="stamp-row">
        <div class="stamp-seal ${has ? 'is-on' : ''}" aria-hidden="true">週</div>
        <div class="stamp-info">
          <p class="stamp-big">${has ? `연속 ${streak}주 점검 중` : '이번 주는 아직 점검 전'}</p>
          <p class="stamp-sub">측정 주 ${esc(state.week)} 기준 · 지금까지 확인한 주 ${stamps.length}주</p>
          <ol class="stamp-weeks" aria-label="최근 6주 점검 기록">${chips.join('')}</ol>
        </div>
      </div>`;
    const btn = $('#btnStamp');
    if (btn) {
      btn.disabled = has;
      btn.textContent = has ? '이번 주 점검 완료 ✓' : '이번 주 점검 스탬프 찍기';
    }
  }

  function renderBookmarks() {
    const list = $('#bookmarkList');
    if (!list) return;
    // 지금 데이터에 없는 북마크는 건너뛴다 (측정 주가 바뀌어 목록에서 빠진 브랜드)
    const rows = bookmarks
      .map((b) => {
        const found = findBrand(b.cat, b.id);
        if (!found) return null;
        const { cat, brand } = found;
        const diff = brand.score - Number(b.score);
        let changeTxt;
        let changeCls;
        if (Math.abs(diff) < 0.005) {
          changeTxt = b.week && b.week !== state.week ? '변동 없음' : '저장 때와 같은 점수';
          changeCls = 'same';
        } else if (diff > 0) {
          changeTxt = `▲ ${f2(diff)}점 상승`;
          changeCls = 'up';
        } else {
          changeTxt = `▼ ${f2(-diff)}점 하락`;
          changeCls = 'down';
        }
        const prev = brand.previous_rank;
        const rankMove =
          prev == null
            ? '지난주 순위 없음'
            : prev - brand.rank > 0
            ? `지난주 ${prev}위 → <b class="mv mv-up">▲ ${prev - brand.rank}</b>`
            : prev - brand.rank < 0
            ? `지난주 ${prev}위 → <b class="mv mv-down">▼ ${brand.rank - prev}</b>`
            : `지난주와 같은 ${brand.rank}위`;
        return `<div class="bm-row">
          <div class="bm-main">
            <a class="bm-name" href="brand/${esc(b.id)}/index.html">${esc(brand.name)}</a>
            <span class="bm-cat"><a href="cat/${esc(cat.key)}/index.html">${esc(cat.name_ko)}</a> · 이번 주 ${brand.rank}위 · ${rankMove} · 출처: GenRank.com 측정 주 ${esc(state.week)}</span>
          </div>
          <div class="bm-score">
            <span class="bm-saved">저장 ${f2(b.score)}점${b.week ? ` (${esc(b.week)} 주)` : ''}</span>
            <span class="bm-now">지금 <b>${f2(brand.score)}점</b></span>
            <span class="bm-change ${changeCls}">${changeTxt}</span>
          </div>
          <div class="bm-links">
            <a href="cat/${esc(cat.key)}/index.html">격차 표</a>
            <a href="${esc(brand.url)}" target="_blank" rel="noopener">GenRank 원문</a>
            <button class="link-btn" type="button" data-act="bm-remove" data-bm-cat="${esc(b.cat)}" data-bm-id="${esc(b.id)}">북마크 빼기</button>
          </div>
        </div>`;
      })
      .filter(Boolean);
    const watchedCats = watches.map((k) => getCat(k)).filter(Boolean);
    const watchRow = watchedCats.length
      ? `<div class="watch-row"><span class="watch-k">관심 업종 ${watchedCats.length}개</span>${watchedCats
          .map((c) => {
            const rc = getIns(c.key);
            return `<span class="watch-chip"><a href="index.html?mode=brief&cat=${esc(c.key)}">${esc(c.name_ko)} <b>${esc(rc.regime)}</b></a><button class="link-btn" type="button" data-act="watch-remove" data-watch-cat="${esc(c.key)}" aria-label="${esc(c.name_ko)} 관심 업종 빼기">빼기</button></span>`;
          })
          .join('')}</div>`
      : '';
    if (!rows.length) {
      list.innerHTML =
        watchRow +
        `<p class="bm-empty">아직 북마크한 브랜드가 없어요. <a href="#industries">업종 인사이트</a>나 <a href="index.html?mode=brief">1분 판도 브리핑</a>, 5라운드 판도 대결 결과에서 <b>내 브랜드 북마크</b>를 누르면 이 자리에 쌓이고, 다음 주에 다시 열면 점수 변화가 표시됩니다.</p>`;
      return;
    }
    list.innerHTML = watchRow + rows.join('\n');
  }

  // ------------------------------------------------------------------------
  // 화면 전환
  // ------------------------------------------------------------------------
  const SCREENS = [
    'screen-title',
    'screen-battle',
    'screen-result',
    'screen-briefpick',
    'screen-brief',
    'screen-duelpick',
    'screen-duel',
    'screen-error',
    'screen-course',
  ];

  function showScreen(id, keepScroll) {
    SCREENS.forEach((s) => {
      const el = document.getElementById(s);
      if (el) el.hidden = s !== id;
    });
    const rk = document.getElementById('rankings');
    if (rk) rk.hidden = !(id === 'screen-title' || id === 'screen-error');
    if (!keepScroll) window.scrollTo(0, 0);
  }

  function disableActions(disabled) {
    ['btnBattle', 'btnBrief', 'btnDuelPick'].forEach((id) => {
      const b = document.getElementById(id);
      if (b) b.disabled = disabled;
    });
  }

  // ------------------------------------------------------------------------
  // 로딩 · 느린 응답 · 오류 상태 UI
  // ------------------------------------------------------------------------
  function setLoading(kind) {
    const box = $('#loadState');
    const msg = $('#loadMsg');
    const retry = $('#btnRetryLoad');
    if (!box || !msg) return;
    box.hidden = false;
    box.dataset.state = kind;
    if (kind === 'loading') {
      msg.innerHTML =
        '잠시만요, 측정 데이터를 불러오고 있어요… <small class="load-sub">보통 1초 안에 끝나요. 8초가 지나도 응답이 없으면 다시 시도 버튼을 보여드릴게요.</small>';
      if (retry) retry.hidden = true;
    } else if (kind === 'slow') {
      msg.innerHTML =
        '평소보다 조금 느려요. 잠시만 더 기다려 주세요… <small class="load-sub">8초까지 기다린 뒤에도 응답이 없으면 다시 시도 버튼을 보여드릴게요.</small>';
      if (retry) retry.hidden = true;
    } else if (kind === 'timeout') {
      msg.innerHTML =
        '응답이 8초를 넘어 요청을 멈췄어요. <small class="load-sub">네트워크 연결이나 데이터 파일을 불러오지 못했어요. 다시 시도해 주세요.</small>';
      if (retry) retry.hidden = false;
    } else {
      box.hidden = true;
      box.dataset.state = 'ready';
    }
  }

  function showError(kind, err) {
    const scr = $('#screen-error');
    if (!scr) return;
    const isTimeout = kind === 'timeout';
    const reason = err && err.message ? err.message : '';
    const lead = isTimeout
      ? '응답이 8초 넘게 걸려 요청을 멈췄어요. 네트워크 연결이나 데이터 파일을 불러오지 못했어요.'
      : '네트워크 연결이나 데이터 파일을 불러오지 못했어요.';
    scr.innerHTML = `
      <div class="error-box" role="alert">
        <div class="error-seal" aria-hidden="true">!</div>
        <h2 class="error-title">측정 데이터를 불러오지 못했어요</h2>
        <p class="error-detail">${esc(lead)}<br>${reason ? esc(reason) + '<br>' : ''}잠시 뒤 <b>다시 시도</b>를 눌러 주세요. 계속 안 되면 아래 이번 주 판도(정적 목록)는 그대로 볼 수 있습니다 — 출처: GenRank.com · 측정 주 ${esc(state.week || '2026-12-27')}.</p>
        <div class="error-actions">
          <button class="btn btn-primary" type="button" data-act="retry-load">다시 시도</button>
          <a class="btn" href="#rankings">이번 주 판도 정적 목록 보기</a>
          <a class="btn btn-ghost" href="cat/places-cafes/index.html">업종 페이지로 바로 가기</a>
        </div>
      </div>`;
    showScreen('screen-error');
  }

  // ------------------------------------------------------------------------
  // 데이터 로딩 (타임아웃 8초 · 느린 응답 안내 · 재시도)
  // ------------------------------------------------------------------------
  async function init() {
    if (state.loading) return;
    state.loading = true;
    disableActions(true);
    setLoading('loading');

    let timedOut = false;
    const ctrl = new AbortController();
    const slowTimer = setTimeout(() => {
      if (state.loading && !timedOut) setLoading('slow');
    }, LOAD_SLOW_MS);
    const toTimer = setTimeout(() => {
      timedOut = true;
      try {
        ctrl.abort();
      } catch (e) {
        /* noop */
      }
    }, LOAD_TIMEOUT_MS);

    try {
      let snapRes;
      let insRes;
      try {
        [snapRes, insRes] = await Promise.all([
          fetch('./data/genrank_snapshot.json', { cache: 'no-cache', signal: ctrl.signal }),
          fetch('./data/insights.json', { cache: 'no-cache', signal: ctrl.signal }),
        ]);
      } catch (e) {
        if (timedOut) throw new Error('TIMEOUT');
        throw new Error('스냅샷·인사이트 파일에 연결하지 못했습니다. (오프라인 또는 파일 없음)');
      }
      if (!snapRes.ok) throw new Error('스냅샷 응답 오류 (HTTP ' + snapRes.status + ')');
      if (!insRes.ok) throw new Error('인사이트 응답 오류 (HTTP ' + insRes.status + ')');
      let data;
      let ins;
      try {
        [data, ins] = await Promise.all([snapRes.json(), insRes.json()]);
      } catch (e) {
        throw new Error('불러온 JSON을 해석하지 못했습니다.');
      }
      if (!data || !Array.isArray(data.categories) || data.categories.length === 0) {
        throw new Error('스냅샷에 업종이 없습니다.');
      }
      if (!ins || !Array.isArray(ins.categories) || ins.categories.length === 0) {
        throw new Error('인사이트 파일에 업종이 없습니다.');
      }
      const cats = data.categories.filter(
        (c) => c && typeof c.key === 'string' && c.name_ko && Array.isArray(c.rankings) && c.rankings.length >= 15
      );
      if (cats.length === 0) throw new Error('대전에 쓸 수 있는 업종(카드 15장 이상)이 없습니다.');

      clearTimeout(slowTimer);
      clearTimeout(toTimer);
      state.loading = false;
      state.data = data;
      state.ins = ins;
      state.cats = cats;
      state.byKey = new Map(cats.map((c) => [c.key, c]));
      state.insByKey = new Map(ins.categories.map((c) => [c.key, c]));
      state.week = data.week_start || '';
      state.prevWeek = data.previous_week || '';
      state.method = data.methodology_version || '';
      state.fetchedDate = (data.fetched_at || '').slice(0, 10);

      setLoading('ready');
      disableActions(false);
      renderMyBar();
      renderBookmarks();
      renderStamp();
      routeFromQuery();
      flushReady();
    } catch (err) {
      clearTimeout(slowTimer);
      clearTimeout(toTimer);
      state.loading = false;
      if (timedOut || (err && err.message === 'TIMEOUT')) {
        setLoading('timeout');
        showError('timeout');
      } else {
        setLoading('idle');
        showError('network', err);
      }
      disableActions(false);
    }
  }

  // ------------------------------------------------------------------------
  // 주소(?mode=…&cat=…&bookmark=…) 라우팅
  // ------------------------------------------------------------------------
  function cleanUrl() {
    try {
      window.history.replaceState(null, '', window.location.pathname + window.location.hash);
    } catch (e) {
      /* noop */
    }
  }

  function scrollToEl(id) {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: 'auto', block: 'start' });
  }

  function routeFromQuery() {
    const p = new URLSearchParams(window.location.search);
    const catKey = p.get('cat');
    const mode = p.get('mode');
    const bmId = p.get('bookmark');

    if (bmId) {
      const targetCat = catKey && state.byKey.has(catKey) ? catKey : (state.cats.find((c) => c.rankings.some((r) => r.id === bmId)) || {}).key;
      const found = targetCat ? findBrand(targetCat, bmId) : null;
      cleanUrl();
      showScreen('screen-title');
      if (found && !isBookmarked(targetCat, bmId)) {
        toggleBookmark(targetCat, bmId, found.brand.name, found.brand.score);
      }
      scrollToEl('bookmarks');
      return;
    }
    if (mode === 'brief' && catKey && state.byKey.has(catKey)) {
      cleanUrl();
      return openBrief(catKey);
    }
    if (mode === 'brief') {
      cleanUrl();
      return showBriefPick();
    }
    if (mode === 'duel' && catKey && state.byKey.has(catKey)) {
      cleanUrl();
      return startDuel(state.byKey.get(catKey));
    }
    if (mode === 'duel') {
      cleanUrl();
      return showDuelPick();
    }
    if (mode === 'battle') {
      cleanUrl();
      return startBattle();
    }
    showScreen('screen-title');
    if (window.location.hash) {
      const id = window.location.hash.slice(1);
      if (['movers', 'landscape', 'industries', 'rankings', 'bookmarks', 'stamp'].includes(id)) scrollToEl(id);
    }
  }

  // ------------------------------------------------------------------------
  // ① 내 업종 1분 판도 — 업종 고르기 (+ 검색 · 빈 결과 안내)
  // ------------------------------------------------------------------------
  function showBriefPick(query) {
    const scr = $('#screen-briefpick');
    const q = (query || '').trim();
    scr.innerHTML = `
      <div class="pick-head">
        <p class="cat-kicker">1분 판도 브리핑 · 측정 주 ${esc(state.week)} · 20개 업종 · 출처: GenRank.com</p>
        <h2>내 업종 1분 판도 보기</h2>
        <p>업종을 고르면 <b>1·2위 격차 · 독주/경합/혼전 판정 · 상위 3개 점유율 · 이번 주 변동 · 추격 난이도</b>와 복사용 1분 브리핑 문구가 한 화면에 나옵니다. 브랜드 이름으로 검색해도 됩니다.</p>
        <div class="brief-search" role="search">
          <label class="sr-only" for="briefSearch">업종·브랜드 검색</label>
          <input id="briefSearch" type="search" placeholder="업종·브랜드 검색 (예: 커피, 스타벅스)" autocomplete="off" value="${esc(q)}">
          <button type="button" class="btn btn-sm btn-ghost" id="briefSearchClear">지우기</button>
        </div>
        <p class="pick-back"><button class="btn btn-ghost" type="button" data-act="home">← 첫 화면으로</button></p>
      </div>
      <div id="briefHits" class="brief-hits" hidden></div>
      <div class="pick-grid" id="briefPickGrid"></div>
      <div id="briefEmpty" class="empty-state" hidden role="status">
        <div class="empty-seal" aria-hidden="true">空</div>
        <h3>선택한 조건에 맞는 브랜드가 없어요.</h3>
        <p>다른 카테고리를 골라 주세요. 검색어를 지우면 20개 업종이 다시 나옵니다.</p>
        <button class="btn btn-primary" type="button" data-act="brief-reset">검색 초기화</button>
      </div>`;
    showScreen('screen-briefpick');
    renderBriefPickList(q);
  }

  function renderBriefPickList(query) {
    const grid = $('#briefPickGrid');
    const hits = $('#briefHits');
    const empty = $('#briefEmpty');
    if (!grid) return;
    const q = (query || '').trim().toLowerCase();
    const catMatch = (c) => {
      const rc = getIns(c.key);
      return (
        !q ||
        c.name_ko.toLowerCase().includes(q) ||
        String(c.name_en || '').toLowerCase().includes(q) ||
        c.key.toLowerCase().includes(q) ||
        (rc && rc.regime.includes(q))
      );
    };
    const cats = state.cats.filter(catMatch).slice().sort((a, b) => Number(isWatched(b.key)) - Number(isWatched(a.key)));
    const brandHits = [];
    if (q) {
      state.cats.forEach((c) => {
        c.rankings.forEach((r) => {
          if (r.name.toLowerCase().includes(q)) brandHits.push({ c, r });
        });
      });
    }
    grid.innerHTML = cats
      .map((c, i) => {
        const rc = getIns(c.key);
        return `<button class="pick-btn" type="button" data-cat="${esc(c.key)}" data-idx="${i + 1}">
            <span class="pick-name">${esc(c.name_ko)}${isWatched(c.key) ? ' <em class="pick-watch">관심 업종</em>' : ''}</span>
            <span class="pick-meta">1위 ${esc(rc.top1.name)} ${f2(rc.top1.score)} · 격차 ${f2(rc.gap12)}점 · ${rc.regime}</span>
          </button>`;
      })
      .join('');
    if (q) {
      hits.hidden = brandHits.length === 0;
      hits.innerHTML =
        `<p class="hits-title">브랜드 이름이 맞는 곳 <span>${brandHits.length}곳</span></p>` +
        `<div class="hits-list">` +
        brandHits
          .slice(0, 12)
          .map(
            ({ c, r }) =>
              `<button class="brand-hit" type="button" data-cat="${esc(c.key)}" data-bm-id="${esc(r.id)}"><b>${esc(r.name)}</b><span>${esc(c.name_ko)} · ${r.rank}위 · ${f2(r.score)}점</span></button>`
          )
          .join('') +
        `</div>`;
    } else {
      hits.hidden = true;
      hits.innerHTML = '';
    }
    const none = cats.length === 0 && brandHits.length === 0;
    grid.hidden = none;
    if (empty) empty.hidden = !none;
  }

  // ------------------------------------------------------------------------
  // 1분 판도 브리핑 화면
  // ------------------------------------------------------------------------
  function gaugeHtml(pct, code, label) {
    const frac = Math.max(0, Math.min(99.2, (pct / GAUGE_MAX) * 100));
    return (
      `<div class="land-gauge big" role="img" aria-label="${esc(label)}">` +
      `<span class="lg-zone z-tight" style="width:${((5 / GAUGE_MAX) * 100).toFixed(1)}%"></span>` +
      `<span class="lg-zone z-contest" style="width:${(((20 - 5) / GAUGE_MAX) * 100).toFixed(1)}%"></span>` +
      `<span class="lg-zone z-dominant" style="width:${(((GAUGE_MAX - 20) / GAUGE_MAX) * 100).toFixed(1)}%"></span>` +
      `<span class="lg-fill ${esc(code)}" style="width:${frac.toFixed(1)}%"></span>` +
      `<span class="lg-mark ${esc(code)}" style="left:${frac.toFixed(1)}%"></span>` +
      `</div>`
    );
  }

  function regimeBadge(rc) {
    return `<span class="regime-badge ${esc(rc.regime_code)}">${esc(rc.regime)}</span>`;
  }

  function moveListHtml(rc) {
    const items = rc.moves || [];
    if (!rc.prev_available) return `<p class="move-note">${esc(rc.move_note)}</p>`;
    if (!items.length) return `<p class="move-note">${esc(rc.move_note)}</p>`;
    return (
      `<p class="move-note">이번 주 변동 — 상승 ${rc.counts.up}곳 · 하락 ${rc.counts.down}곳${rc.counts.new ? ` · 신규 진입 ${rc.counts.new}곳` : ''} (지난주 순위와 비교)</p>` +
      `<ul class="move-list">` +
      items
        .map(
          (m) =>
            `<li class="move-row"><span class="mv-big ${m.delta > 0 ? 'up' : 'down'}">${m.delta > 0 ? '▲ ' + m.delta : '▼ ' + -m.delta}</span>` +
            `<a class="move-name" href="brand/${esc(m.id)}/index.html">${esc(m.name)}</a>` +
            `<span class="move-pos">지난주 ${m.previous_rank}위 → 이번 주 ${m.rank}위 · ${f2(m.score)}점</span>` +
            `<a class="move-src" href="${esc(m.url)}" target="_blank" rel="noopener">GenRank 원문</a></li>`
        )
        .join('') +
      `</ul>`
    );
  }

  function buildCategoryBrief(catKey) {
    const cat = getCat(catKey);
    const rc = getIns(catKey);
    return (
      `[${state.week} 기준] ${cat.name_ko} AI 추천 판도 — 1위 ${rc.top1.name} ${f2(rc.top1.score)}점, 2위 ${rc.top2.name} ${f2(rc.top2.score)}점 ` +
      `(격차 ${f2(rc.gap12)}점 · 1위의 ${rc.gap12_pct}%, 판정 '${rc.regime}'). 상위 3개 점유율 ${rc.top3_share_pct}%. 이번 주 변동: ${rc.move_note} ` +
      `(출처: GenRank.com ${cat.url}) 더 보기: ${SITE}/cat/${cat.key}/`
    );
  }

  function buildBattleBrief(cats) {
    const lines = [`[${state.week} 기준] 이번 주 AI 추천 판도 1분 브리핑 — ${cats.length}개 업종`];
    cats.forEach((c) => {
      const rc = getIns(c.key);
      lines.push(
        `· ${c.name_ko}: 1위 ${rc.top1.name} ${f2(rc.top1.score)}점 vs 2위 ${rc.top2.name} ${f2(rc.top2.score)}점 — 격차 ${f2(rc.gap12)}점(1위의 ${rc.gap12_pct}%), 판정 '${rc.regime}', 상위 3개 점유율 ${rc.top3_share_pct}% — ${c.url}`
      );
    });
    lines.push(`출처: GenRank.com · 온닮이 랭크 대전 ${VERSION} ${SITE}/`);
    return lines.join('\n');
  }

  function openBrief(catKey) {
    const cat = getCat(catKey);
    const rc = getIns(catKey);
    const scr = $('#screen-brief');
    const chase = rc.chase.slice(0, 5);
    const bmChips = cat.rankings.map((r) => bmButton(cat.key, r)).join('');
    scr.innerHTML = `
      <div class="brief-inner">
        <header class="brief-head">
          <p class="brief-kicker">1분 판도 브리핑 · 측정 주 ${esc(state.week)} · 방법론 v${esc(state.method)} · 출처: GenRank.com</p>
          <h2 class="brief-title">${esc(cat.name_ko)} <span>AI 6곳 종합 점수 상위 ${cat.rankings.length}개 · 전체 ${i18n(cat.total)}곳 · 질문 ${cat.questions ?? '-'}개</span></h2>
          <p class="brief-sub">${regimeBadge(rc)} 이번 주 판정은 <b>${esc(rc.regime)}</b> — ${
      rc.regime_code === 'dominant'
        ? '1위가 뚜렷하게 앞서 있습니다.'
        : rc.regime_code === 'tight'
        ? '1·2위가 사실상 붙어 있어 한 주 만에 뒤집힐 수 있습니다.'
        : '1위가 앞서지만 상위권 추격이 만만치 않습니다.'
    }</p>
          <p class="brief-watch">${watchButton(cat.key)}</p>
        </header>
        <p class="brief-sentence">${esc(rc.insight)}</p>
        <div class="brief-metrics">
          <div class="bm-metric"><span class="bm-k">1·2위 격차</span><span class="bm-v">${f2(rc.gap12)}<small>점</small></span><span class="bm-s">1위의 ${rc.gap12_pct}%</span></div>
          <div class="bm-metric"><span class="bm-k">상위 3개 점유율</span><span class="bm-v">${rc.top3_share_pct}<small>%</small></span><span class="bm-s">상위 15개 점수 합 기준</span></div>
          <div class="bm-metric"><span class="bm-k">판정</span><span class="bm-v bm-regime ${rc.regime_code}">${esc(rc.regime)}</span><span class="bm-s">격차율 20%↑ 또는 점유율 50%↑ = 독주</span></div>
        </div>
        ${gaugeHtml(rc.gap12_pct, rc.regime_code, `${cat.name_ko} 1·2위 격차율 ${rc.gap12_pct}%, 판정 ${rc.regime}`)}
        <div class="brief-top">
          <div class="bt-col is-first">
            <span class="bt-rank">1위</span>
            <a class="bt-name" href="brand/${esc(rc.top1.id)}/index.html">${esc(rc.top1.name)}</a>
            <span class="bt-score">${f2(rc.top1.score)}점</span>
            <a class="bt-src" href="${esc(rc.top1.url)}" target="_blank" rel="noopener">GenRank.com 원문</a>
          </div>
          <div class="bt-col">
            <span class="bt-rank">2위</span>
            <a class="bt-name" href="brand/${esc(rc.top2.id)}/index.html">${esc(rc.top2.name)}</a>
            <span class="bt-score">${f2(rc.top2.score)}점</span>
            <a class="bt-src" href="${esc(rc.top2.url)}" target="_blank" rel="noopener">GenRank.com 원문</a>
          </div>
          <a class="bt-cat-link" href="${esc(cat.url)}" target="_blank" rel="noopener">업종 원문 페이지 ↗</a>
        </div>

        <h3 class="brief-h">추격 난이도 — 2~${Math.min(6, cat.rankings.length)}위 <span>바로 위 순위까지 점수 차 · 1위 대비 비율</span></h3>
        <ul class="chase-list">
          ${chase
            .map(
              (ch) =>
                `<li class="chase-row"><span class="chase-rank">${ch.rank}위</span><b class="chase-name">${esc(ch.name)}</b>` +
                `<span class="chase-score">${f2(ch.score)}점</span>` +
                `<span class="chase-gap">윗순위 ${esc(ch.above_name)}까지 <b>${f2(ch.gap_to_above)}점</b> 부족</span>` +
                `<span class="chase-sub">1위 대비 ${ch.pct_of_leader}%</span></li>`
            )
            .join('')}
        </ul>

        <h3 class="brief-h">이번 주 변동 <span>지난주 순위 − 이번 주 순위 · 출처: GenRank.com</span></h3>
        <div class="move-block">${moveListHtml(rc)}</div>

        <h3 class="brief-h">1분 브리핑 문구 <span>복사해서 팀·거래처 메신저에 붙여넣기</span></h3>
        <textarea id="briefText" class="brief-text" readonly rows="4">${esc(buildCategoryBrief(catKey))}</textarea>
        <div class="share-actions">
          <button class="btn btn-primary" type="button" data-act="copy-brief" data-target="briefText" data-status="briefCopyStatus">1분 브리핑 문구 복사</button>
          <span class="copy-status" id="briefCopyStatus" role="status" aria-live="polite"></span>
        </div>
        <p class="brief-src">모든 수치는 GenRank.com API v2 실응답(측정 주 ${esc(state.week)})에서 계산했습니다. 출처: GenRank.com · <a href="${esc(cat.url)}" target="_blank" rel="noopener">${esc(cat.name_ko)} 원문</a></p>
      </div>

      <section class="next-actions" aria-labelledby="briefNextTitle">
        <h3 id="briefNextTitle" class="na-title">바로 이어서 할 일</h3>
        <div class="na-grid">
          <div class="na-card">
            <h4><span aria-hidden="true">①</span> 내 브랜드 북마크</h4>
            <p>이 업종 상위 15개 중 경쟁 브랜드를 눌러 두면 홈의 '내 브랜드 북마크'에서 다음 주 점수·순위 변화를 바로 봅니다.</p>
            <div class="bm-chips">${bmChips}</div>
          </div>
          <div class="na-card">
            <h4><span aria-hidden="true">②</span> 이 업종 상세 비교로 이동</h4>
            <div class="na-links">
              <a href="cat/${esc(cat.key)}/index.html">${esc(cat.name_ko)} 상위 15개 격차·추격 표</a>
              <a href="brand/${esc(rc.top1.id)}/index.html">1위 ${esc(rc.top1.name)} 브랜드 페이지</a>
              <a href="brand/${esc(rc.top2.id)}/index.html">2위 ${esc(rc.top2.name)} 브랜드 페이지</a>
            </div>
          </div>
          <div class="na-card">
            <h4><span aria-hidden="true">③</span> 원문 확인 · 다른 업종 비교</h4>
            <div class="na-links">
              <a href="${esc(cat.url)}" target="_blank" rel="noopener">GenRank.com ${esc(cat.name_ko)} 원문</a>
              <a href="${esc(rc.top1.url)}" target="_blank" rel="noopener">1위 ${esc(rc.top1.name)} 원문 페이지</a>
              <button class="link-btn" type="button" data-act="briefpick">다른 업종 바로 비교하기 →</button>
              <button class="link-btn" type="button" data-act="duel-cat" data-cat="${esc(cat.key)}">이 업종으로 5문제 도전 →</button>
            </div>
          </div>
        </div>
      </section>
      <div class="result-actions">
        <button class="btn btn-primary" type="button" data-act="briefpick">다른 업종 보기</button>
        <button class="btn btn-ghost" type="button" data-act="home">첫 화면으로</button>
      </div>`;
    showScreen('screen-brief');
    syncBookmarkButtons();
    markStamp('1분 판도 브리핑 확인');
    const h = $('.brief-title', scr);
    if (h) {
      h.setAttribute('tabindex', '-1');
      h.focus({ preventScroll: true });
    }
  }

  // ------------------------------------------------------------------------
  // 모드 A · 5라운드 판도 대결 (v1 엔진 유지 + 판세 인사이트 한 줄)
  // ------------------------------------------------------------------------
  function samplePool(cat) {
    const r = cat.rankings;
    const strong = r[Math.floor(Math.random() * 4)];
    const mid = r[4 + Math.floor(Math.random() * 4)];
    const ids = new Set([strong.id, mid.id]);
    let i1;
    let i2;
    do {
      i1 = 8 + Math.floor(Math.random() * 7);
    } while (ids.has(r[i1].id));
    ids.add(r[i1].id);
    do {
      i2 = 8 + Math.floor(Math.random() * 7);
    } while (ids.has(r[i2].id));
    return shuffle([strong, mid, r[i1], r[i2]]);
  }

  function startBattle() {
    if (!state.data) return;
    const cats = shuffle(state.cats).slice(0, Math.min(5, state.cats.length));
    battle = {
      hpP: 100,
      hpR: 100,
      round: 0,
      total: cats.length,
      cats,
      streak: 0,
      maxStreak: 0,
      crits: 0,
      rivalCrits: 0,
      history: [],
      cur: null,
    };
    showScreen('screen-battle');
    nextRound();
  }

  function nextRound() {
    const cat = battle.cats[battle.round];
    const pool = samplePool(cat);
    const rivalCard = pool[0];
    const cards = pool.slice(1);
    battle.cur = {
      cat,
      cards,
      rivalCard,
      roundMax: Math.max(...pool.map((x) => x.score)),
      tactic: 'attack',
      phase: 'choose',
      picked: -1,
      rec: null,
    };
    $('#battleReveal').hidden = true;
    $('#battleReveal').innerHTML = '';
    $('#battleStage').hidden = false;
    renderBattle();
  }

  function renderHud() {
    const pips = battle.cats
      .map((_, i) => {
        const h = battle.history[i];
        let cls = 'round-pip';
        if (h) cls += h.winner === 'player' ? ' is-win' : h.winner === 'rival' ? ' is-lose' : ' is-draw';
        if (i === battle.round) cls += ' is-now';
        return `<span class="${cls}" title="제${i + 1}라운드"><span>${i + 1}</span></span>`;
      })
      .join('');
    const streakNote = battle.streak >= 2 ? `<span class="hud-streak">연승 ×${battle.streak}</span>` : '';
    $('#battleHud').innerHTML = `
      <div class="hud-side player">
        <img class="hud-avatar" src="assets/chars/h001.webp" alt="" width="480" height="623">
        <div class="hud-info">
          <div class="hud-line"><span class="hud-name">온닮이 진영</span><span class="hud-hpnum">${battle.hpP}<small> / 100</small></span></div>
          <div class="hud-hpbar" role="progressbar" aria-label="온닮이 진영 체력" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${battle.hpP}"><span class="hud-hpfill" style="width:${Math.max(0, battle.hpP)}%"></span></div>
        </div>
      </div>
      <div class="hud-rounds" aria-label="라운드 진행">${pips}${streakNote}</div>
      <div class="hud-side rival">
        <img class="hud-avatar" src="assets/chars/h006.webp" alt="" width="480" height="623">
        <div class="hud-info">
          <div class="hud-line"><span class="hud-name">라이벌 진영</span><span class="hud-hpnum">${battle.hpR}<small> / 100</small></span></div>
          <div class="hud-hpbar" role="progressbar" aria-label="라이벌 진영 체력" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${battle.hpR}"><span class="hud-hpfill" style="width:${Math.max(0, battle.hpR)}%"></span></div>
        </div>
      </div>`;
  }

  function renderBattle() {
    const cur = battle.cur;
    renderHud();
    const cat = cur.cat;
    const rc = getIns(cat.key);
    const cardsHtml = cur.cards
      .map(
        (c, i) => `
        <button class="bcard" type="button" data-card="${i}" aria-label="${esc(c.name)} 카드 선택">
          <span class="bcard-top"><span class="bcard-no" aria-hidden="true">${NUM[i]}</span><span class="bcard-cat">${esc(cat.name_ko)}</span></span>
          <span class="bcard-name">${esc(c.name)}</span>
          <span class="bcard-foot"><span>GenRank ${esc(state.week)} 주</span><span class="lock">점수 공개 전</span></span>
        </button>`
      )
      .join('');
    const tacticHtml = Object.values(TACTICS)
      .map(
        (t) => `
        <button class="tactic-btn ${cur.tactic === t.id ? 'is-on' : ''}" type="button" data-tactic="${t.id}" aria-pressed="${cur.tactic === t.id}">
          <span class="tactic-head"><span class="tactic-name">${t.name}</span><span class="tactic-mark" aria-hidden="true"></span></span>
          <span class="tactic-desc">${t.desc}</span>
        </button>`
      )
      .join('');
    const streakHint =
      battle.streak >= 1 ? ` 지금 <b>${battle.streak}연승</b> — 이번 판을 이기면 ${battle.streak >= 3 ? '최대 ' : ''}연승 콤보가 붙습니다.` : '';
    $('#battleStage').innerHTML = `
      <div class="cat-banner">
        <div class="cat-banner-left">
          <span class="cat-rd">제 ${battle.round + 1} 라운드 / ${battle.total}</span>
          <h2 class="cat-name">${esc(cat.name_ko)}</h2>
          <span class="cat-count">GenRank AI 6곳 종합 · 상위 15장 중 4장 · 측정 주 ${esc(state.week)} · ${regimeBadge(rc)} 격차 ${rc.gap12_pct}%</span>
        </div>
        <a class="cat-link" href="${esc(cat.url)}" target="_blank" rel="noopener">GenRank.com에서 보기 ↗</a>
      </div>
      <div class="arena">
        <div class="rival-zone">
          <div class="zone-label"><b>라이벌 진영</b><span>카드 1장 비공개</span></div>
          <div class="rival-card is-back" id="rivalCard" aria-label="라이벌의 카드는 아직 공개되지 않았습니다"><span class="back-note">내 카드를 고르면 공개됩니다</span></div>
        </div>
        <div class="player-zone">
          <div class="zone-label"><b>온닮이 진영</b><span>① 전술 선택 → ② 카드 선택</span></div>
          <div class="zones">
            <div class="tactic-row" role="group" aria-label="전술 선택">${tacticHtml}</div>
            <div class="card-row">${cardsHtml}</div>
            <p class="hint-line">세 장 중 <b>AI 6곳이 가장 높게 평가할 것 같은 브랜드</b>를 고르세요. 점수는 충돌 순간 공개됩니다.${streakHint}</p>
          </div>
        </div>
      </div>`;

    $$('.tactic-btn', $('#battleStage')).forEach((b) =>
      b.addEventListener('click', () => {
        if (!battle || battle.cur.phase !== 'choose') return;
        battle.cur.tactic = b.dataset.tactic;
        $$('.tactic-btn', $('#battleStage')).forEach((x) => {
          const on = x.dataset.tactic === battle.cur.tactic;
          x.classList.toggle('is-on', on);
          x.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
      })
    );
    $$('.bcard', $('#battleStage')).forEach((b) => b.addEventListener('click', () => pickCard(Number(b.dataset.card))));
  }

  function pickCard(i) {
    const cur = battle.cur;
    if (!cur || cur.phase !== 'choose') return;
    cur.phase = 'reveal';
    cur.picked = i;
    const p = cur.cards[i];
    const r = cur.rivalCard;
    const tac = TACTICS[cur.tactic];
    const diff = p.score - r.score;
    const base = 6 + (34 * Math.abs(diff)) / cur.roundMax;
    const streakBefore = battle.streak;
    const hpPBefore = battle.hpP;
    const hpRBefore = battle.hpR;
    let winner = 'draw';
    let crit = false;
    let dmg = 0;
    let comboMul = 1;
    let tacticMul = 1;
    let keptStreak = false;

    if (diff > 0) {
      winner = 'player';
      crit = p.score >= 2 * r.score;
      comboMul = 1 + Math.min(0.3, 0.1 * streakBefore);
      tacticMul = tac.winMul;
      dmg = Math.min(60, Math.round(base * (crit ? 1.5 : 1) * comboMul * tacticMul));
      battle.hpR = Math.max(0, battle.hpR - dmg);
      battle.streak = streakBefore + 1;
      battle.maxStreak = Math.max(battle.maxStreak, battle.streak);
      if (crit) battle.crits += 1;
    } else if (diff < 0) {
      winner = 'rival';
      crit = r.score >= 2 * p.score;
      tacticMul = tac.loseMul;
      dmg = Math.min(60, Math.round(base * (crit ? 1.5 : 1) * tacticMul));
      battle.hpP = Math.max(0, battle.hpP - dmg);
      if (tac.keepStreak) keptStreak = true;
      else battle.streak = 0;
      if (crit) battle.rivalCrits += 1;
    }

    const rec = {
      round: battle.round,
      cat: cur.cat,
      player: p,
      rival: r,
      winner,
      diff,
      base,
      crit,
      comboMul,
      tacticMul,
      dmg,
      tactic: tac,
      streakBefore,
      keptStreak,
      hpPBefore,
      hpRBefore,
      hpPAfter: battle.hpP,
      hpRAfter: battle.hpR,
      roundMax: cur.roundMax,
    };
    cur.rec = rec;
    battle.history.push(rec);
    renderHud();
    renderReveal(rec);
  }

  function renderReveal(rec) {
    const stage = $('#battleStage');
    const panel = $('#battleReveal');
    stage.hidden = true;

    const isWin = rec.winner === 'player';
    const isLose = rec.winner === 'rival';
    const stamp = isWin ? '勝' : isLose ? '敗' : '和';
    const stampCls = isWin ? 'win' : isLose ? 'lose' : 'draw';
    const comeback = isWin && rec.crit && rec.hpPBefore <= 25;
    const title = isWin ? (comeback ? '역전의 일격!' : '승리') : isLose ? '패배' : '무승부';
    const sub = isWin
      ? `라이벌 진영에 <b>${rec.dmg}</b> 데미지`
      : isLose
      ? `온닮이 진영에 <b>${rec.dmg}</b> 피해`
      : '두 카드의 점수가 같아 데미지가 없습니다';

    let banner = '';
    if (isWin && rec.crit) banner = '<span class="verdict-banner crit">크리티컬! 점수 2배 이상</span>';
    else if (isWin && rec.comboMul > 1) banner = `<span class="verdict-banner">연승 콤보 ×${rec.comboMul.toFixed(1)}</span>`;
    else if (isLose && rec.keptStreak && rec.streakBefore >= 1) banner = `<span class="verdict-banner">방어 예측 — ${rec.streakBefore}연승 유지</span>`;
    else if (rec.crit) banner = '<span class="verdict-banner crit">상대 크리티컬</span>';

    const breakdown =
      rec.winner === 'draw'
        ? `<li>점수가 같아 무승부 — <b>데미지 0</b></li>`
        : `<li>기본 데미지 <b>${rec.base.toFixed(1)}</b></li>
           ${rec.crit ? '<li>크리티컬 <b>×1.5</b></li>' : ''}
           ${isWin && rec.comboMul > 1 ? `<li>연승 콤보 <b>×${rec.comboMul.toFixed(1)}</b></li>` : ''}
           <li>전술 ${rec.tactic.name} <b>×${rec.tacticMul}</b></li>
           <li class="dmg-total">최종 데미지 <b>${rec.dmg}</b></li>`;

    const p = rec.player;
    const r = rec.rival;
    const cat = rec.cat;
    const rc = getIns(cat.key);
    const diffAbs = Math.abs(rec.diff);
    let why;
    if (isWin) {
      why = `<b>${esc(p.name)}</b> ${f2(p.score)}점이 <b>${esc(r.name)}</b> ${f2(r.score)}점을 ${f2(diffAbs)}점 앞섰습니다. GenRank.com <b>${esc(cat.name_ko)}</b> 랭킹 순위 — ${esc(p.name)} ${p.rank}위 · ${esc(r.name)} ${r.rank}위.${
        rec.crit ? ' 점수가 2배 이상 벌어져 크리티컬이 터졌습니다.' : ''
      }`;
    } else if (isLose) {
      why = `<b>${esc(r.name)}</b> ${f2(r.score)}점이 <b>${esc(p.name)}</b> ${f2(p.score)}점보다 ${f2(diffAbs)}점 높았습니다. GenRank.com <b>${esc(cat.name_ko)}</b> 랭킹 순위 — ${esc(r.name)} ${r.rank}위 · ${esc(p.name)} ${p.rank}위.${
        rec.keptStreak && rec.streakBefore >= 1 ? ' 방어 예측 전술이 연승을 지켜 냈습니다.' : ''
      }`;
    } else {
      why = `두 브랜드의 GenRank.com 점수가 똑같아 무승부입니다.`;
    }

    const lastRound = battle.round + 1 >= battle.total || battle.hpP <= 0 || battle.hpR <= 0;
    const nextLabel = lastRound ? '최종 결과 보기 →' : '다음 라운드 →';

    panel.innerHTML = `
      <div class="reveal-inner" role="region" aria-label="라운드 결과">
        <div class="reveal-head">
          <div class="verdict-stamp ${stampCls}" aria-hidden="true">${stamp}</div>
          <div>
            <div class="verdict-title">${title}</div>
            <div class="verdict-sub">${sub}</div>
          </div>
          ${banner}
        </div>
        <div class="vs-grid">
          <div class="vs-col ${isWin ? 'is-winner' : ''}">
            <div class="vs-label">온닮이 진영 · 내 카드</div>
            <div class="vs-brand">${esc(p.name)}</div>
            <div class="vs-meta"><span class="score-big" data-target="${p.score}">${f2(p.score)}</span><span class="vs-rank">${p.rank}위 / 15장${p.previous_rank ? ` · 지난주 ${p.previous_rank}위` : ''}</span></div>
            <div class="vs-links">출처: GenRank.com · <a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.name)} 원문</a></div>
          </div>
          <div class="vs-mid" aria-hidden="true">${isWin ? '＞' : isLose ? '＜' : '＝'}</div>
          <div class="vs-col ${isLose ? 'is-winner' : ''}">
            <div class="vs-label">라이벌 진영 · 상대 카드</div>
            <div class="vs-brand">${esc(r.name)}</div>
            <div class="vs-meta"><span class="score-big" data-target="${r.score}">${f2(r.score)}</span><span class="vs-rank">${r.rank}위 / 15장${r.previous_rank ? ` · 지난주 ${r.previous_rank}위` : ''}</span></div>
            <div class="vs-links">출처: GenRank.com · <a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.name)} 원문</a></div>
          </div>
        </div>
        <p class="vs-gap">점수 차 <b>${f2(diffAbs)}점</b> · AI 6곳 종합 점수(GenRank.com)</p>
        <p class="vs-insight">이 업종 판세 — ${regimeBadge(rc)} 1·2위 격차 ${f2(rc.gap12)}점(1위의 ${rc.gap12_pct}%) · 상위 3개 점유율 ${rc.top3_share_pct}% · 1위 ${esc(rc.top1.name)} ${f2(rc.top1.score)}점</p>
        <ul class="breakdown">${breakdown}</ul>
        <p class="why">${why}</p>
        <p class="reveal-src">출처: GenRank.com · 측정 주 ${esc(cat.week_start || state.week)} (방법론 v${esc(state.method)}) · <a href="${esc(cat.url)}" target="_blank" rel="noopener">${esc(cat.name_ko)} 업종 원문</a> · <a href="cat/${esc(cat.key)}/index.html">${esc(cat.name_ko)} 격차 표</a></p>
        <div class="reveal-actions">
          <button class="btn btn-primary" type="button" data-act="${lastRound ? 'battle-finish' : 'battle-next'}">${nextLabel}</button>
        </div>
      </div>`;
    panel.hidden = false;
    $$('.score-big[data-target]', panel).forEach((el) => animateScore(el, Number(el.dataset.target), f2));
    const btn = $('[data-act]', panel);
    if (btn) btn.focus({ preventScroll: true });
  }

  function battleNext() {
    battle.round += 1;
    nextRound();
  }

  function finishBattle() {
    const hpP = battle.hpP;
    const hpR = battle.hpR;
    let outcome;
    if (hpP > hpR) outcome = 'win';
    else if (hpR > hpP) outcome = 'lose';
    else if (battle.crits > battle.rivalCrits) outcome = 'win';
    else if (battle.rivalCrits > battle.crits) outcome = 'lose';
    else if (battle.maxStreak >= 2) outcome = 'win';
    else outcome = 'draw';

    const wins = battle.history.filter((h) => h.winner === 'player').length;
    const losses = battle.history.filter((h) => h.winner === 'rival').length;
    const grade = GRADES.find((g) => wins >= g.min && (g.hp === undefined || (wins >= 5 ? hpP >= g.hp : true)));

    lastResult = {
      mode: 'battle',
      outcome,
      outcomeLabel: outcome === 'win' ? '승리' : outcome === 'lose' ? '패배' : '무승부',
      grade,
      wins,
      losses,
      hpP,
      hpR,
      maxStreak: battle.maxStreak,
      crits: battle.crits,
      history: battle.history.slice(),
    };
    markStamp('5라운드 판도 대결 완료');
    renderResult(lastResult);
  }

  // ------------------------------------------------------------------------
  // 모드 B · 도전! 카테고리 선택전 (Higher or Lower)
  // ------------------------------------------------------------------------
  function showDuelPick() {
    const scr = $('#screen-duelpick');
    scr.innerHTML = `
      <div class="pick-head">
        <p class="cat-kicker">GENRANK.COM RANKING QUIZ · 측정 주 ${esc(state.week)}</p>
        <h2>도전! 카테고리 선택전</h2>
        <p>카테고리 하나를 고르면 상위 15개 브랜드 중 두 개가 나옵니다. <b>AI 6곳 종합 점수가 더 높은 쪽</b>을 5문제 동안 맞혀 보세요. 하트는 3개, 틀리면 1개씩 줄어듭니다.</p>
        <p class="pick-back"><button class="btn btn-ghost" type="button" data-act="home">← 첫 화면으로</button></p>
      </div>
      <div class="pick-grid">
        ${state.cats
          .map((c, i) => {
            const rc = getIns(c.key);
            return `
          <button class="pick-btn" type="button" data-cat="${esc(c.key)}" data-idx="${i + 1}">
            <span class="pick-name">${esc(c.name_ko)}</span>
            <span class="pick-meta">브랜드 ${i18n(c.total)}곳 · 질문 ${c.questions ?? '-'}개 · ${rc.regime} · 1위 ${esc(rc.top1.name)}</span>
          </button>`;
          })
          .join('')}
      </div>`;
    showScreen('screen-duelpick');
  }

  function makeDuelQuestions(cat) {
    const r = cat.rankings;
    const out = [];
    const seen = new Set();
    let guard = 0;
    while (out.length < 5 && guard < 800) {
      guard += 1;
      const d = 1 + Math.floor(Math.random() * 6);
      const i = Math.floor(Math.random() * r.length);
      const j = i + d;
      if (j >= r.length) continue;
      const a = r[i];
      const b = r[j];
      if (a.score === b.score) continue;
      const key = a.id + '|' + b.id;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(Math.random() < 0.5 ? { left: a, right: b } : { left: b, right: a });
    }
    for (let i = 0; i < r.length && out.length < 5; i++) {
      for (let j = i + 1; j < r.length && out.length < 5; j++) {
        const a = r[i];
        const b = r[j];
        if (a.score === b.score) continue;
        const key = a.id + '|' + b.id;
        if (seen.has(key)) continue;
        seen.add(key);
        out.push(Math.random() < 0.5 ? { left: a, right: b } : { left: b, right: a });
      }
    }
    return out;
  }

  function startDuel(cat) {
    if (!state.data || !cat) return;
    const questions = makeDuelQuestions(cat);
    if (!questions.length) {
      const scr = $('#screen-duel');
      scr.innerHTML = `<div class="empty-state" role="status">
        <div class="empty-seal" aria-hidden="true">空</div>
        <h3>선택한 조건에 맞는 브랜드가 없어요.</h3>
        <p>다른 카테고리를 골라 주세요. 이 업종 상위 15개에 점수가 다른 두 브랜드가 없습니다.</p>
        <button class="btn btn-primary" type="button" data-act="duelpick">다른 카테고리 고르기</button>
      </div>`;
      showScreen('screen-duel');
      return;
    }
    duel = {
      cat,
      total: 5,
      qIndex: 0,
      hearts: 3,
      correct: 0,
      combo: 0,
      maxCombo: 0,
      questions,
      history: [],
    };
    showScreen('screen-duel');
    renderDuel();
  }

  function renderDuel() {
    const d = duel;
    const scr = $('#screen-duel');
    const q = d.questions[d.qIndex];
    const h = d.history[d.qIndex];
    const answered = !!h;
    const rc = getIns(d.cat.key);
    const hearts = [0, 1, 2].map((i) => `<span class="heart ${i < d.hearts ? '' : 'is-off'}"></span>`).join('');
    const cards = ['left', 'right']
      .map((side) => {
        const b = q[side];
        const other = q[side === 'left' ? 'right' : 'left'];
        const isChosen = answered && h.chosenSide === side;
        const isHigher = b.score > other.score;
        let cls = 'duel-card';
        if (answered) {
          if (isHigher) cls += ' is-correct';
          else if (isChosen) cls += ' is-wrong';
        }
        return `<button class="${cls}" type="button" data-side="${side}" ${answered ? 'disabled' : ''}>
          <span class="duel-side"><span>${side === 'left' ? '왼쪽 카드' : '오른쪽 카드'}</span>${isChosen ? '<span class="pick-badge">내 선택</span>' : ''}</span>
          <span class="duel-card-name">${esc(b.name)}</span>
          <span class="duel-card-foot">${
            answered
              ? `<span class="duel-card-score" data-target="${b.score}">${f2(b.score)}</span>점 · 이 업종 ${b.rank}위`
              : '점수 공개 전 · GenRank AI 6곳 종합'
          }</span>
        </button>`;
      })
      .join('');

    scr.innerHTML = `
      <div class="duel-hud">
        <span class="duel-progress">도전! 카테고리 선택전 · <b>${d.qIndex + 1}</b> / ${d.total} 문제</span>
        <span class="hearts" aria-label="남은 하트 ${d.hearts}개">${hearts}<span class="duel-progress">하트 ${d.hearts}</span></span>
      </div>
      <p class="duel-cat">${esc(d.cat.name_ko)} · ${regimeBadge(rc)} 격차 ${rc.gap12_pct}%</p>
      <h2 class="duel-q">AI 6곳 종합 점수가 더 높은 쪽은?</h2>
      <p class="duel-sub">GenRank.com ${esc(d.cat.name_ko)} 상위 ${d.cat.rankings.length}개 중 두 브랜드 · 측정 주 ${esc(state.week)} · 고르면 실제 점수가 공개됩니다.</p>
      <div class="duel-cards">${cards}</div>
      ${answered ? duelVerdictHtml(h) : ''}
      <div class="duel-actions" style="justify-content:flex-start">
        <button class="btn btn-ghost" type="button" data-act="duelpick">다른 카테고리 고르기</button>
        <button class="btn btn-ghost" type="button" data-act="home">첫 화면으로</button>
      </div>`;

    $$('.duel-card', scr).forEach((btn) => btn.addEventListener('click', () => answerDuel(btn.dataset.side)));
    if (answered) $$('.duel-card-score', scr).forEach((el) => animateScore(el, Number(el.dataset.target), f2));
  }

  function duelVerdictHtml(h) {
    const cat = duel.cat;
    const rc = getIns(cat.key);
    const gap = Math.abs(h.chosen.score - h.other.score);
    const isFinal = duel.qIndex + 1 >= duel.total || duel.hearts === 0;
    return `<div class="duel-verdict" role="status">
      <div>${h.ok ? '<span class="v-ok">정답!</span>' : '<span class="v-no">오답</span>'} <b>${esc(h.chosen.name)}</b> ${f2(h.chosen.score)}점 vs <b>${esc(h.other.name)}</b> ${f2(h.other.score)}점 — 점수 차 ${f2(gap)}점.</div>
      <div>GenRank.com <b>${esc(cat.name_ko)}</b> 랭킹 순위 — ${esc(h.chosen.name)} ${h.chosen.rank}위 · ${esc(h.other.name)} ${h.other.rank}위. 이 업종 판세 ${regimeBadge(rc)} · 1·2위 격차 ${rc.gap12_pct}% · 출처: GenRank.com · 측정 주 ${esc(cat.week_start || state.week)} · <a href="${esc(h.chosen.url)}" target="_blank" rel="noopener">${esc(h.chosen.name)} 원문</a> · <a href="${esc(h.other.url)}" target="_blank" rel="noopener">${esc(h.other.name)} 원문</a> · <a href="${esc(cat.url)}" target="_blank" rel="noopener">${esc(cat.name_ko)} 랭킹 원문</a></div>
      <div class="duel-actions"><button class="btn btn-primary" type="button" data-act="duel-next">${isFinal ? '결과 보기 →' : '다음 문제 →'}</button></div>
    </div>`;
  }

  function answerDuel(side) {
    const d = duel;
    if (!d || d.history[d.qIndex]) return;
    const q = d.questions[d.qIndex];
    const chosen = q[side];
    const other = q[side === 'left' ? 'right' : 'left'];
    const ok = chosen.score > other.score;
    if (ok) {
      d.correct += 1;
      d.combo += 1;
      d.maxCombo = Math.max(d.maxCombo, d.combo);
    } else {
      d.combo = 0;
      d.hearts = Math.max(0, d.hearts - 1);
    }
    d.history[d.qIndex] = { q, chosenSide: side, chosen, other, ok };
    renderDuel();
    const btn = $('[data-act="duel-next"]', $('#screen-duel'));
    if (btn) btn.focus({ preventScroll: true });
  }

  function duelNext() {
    if (duel.qIndex + 1 >= duel.total || duel.hearts === 0) return finishDuel();
    duel.qIndex += 1;
    renderDuel();
  }

  function finishDuel() {
    const c = duel.correct;
    const grade = c >= 5 ? GRADES[0] : c >= 4 ? GRADES[2] : c >= 3 ? GRADES[3] : c >= 2 ? GRADES[4] : GRADES[5];
    const outcome = c >= 5 ? 'win' : c >= 3 ? 'win' : c >= 2 ? 'draw' : 'lose';
    lastResult = {
      mode: 'duel',
      cat: duel.cat,
      correct: c,
      total: duel.total,
      hearts: duel.hearts,
      maxCombo: duel.maxCombo,
      grade: { ...grade, desc: `${duel.cat.name_ko} ${duel.total}문제 중 ${c}문제 정답 — ${grade.desc}` },
      outcome,
      outcomeLabel: c >= 5 ? '만점' : c >= 4 ? '우수' : c >= 3 ? '통과' : '재도전',
      history: duel.history.slice(),
    };
    markStamp('카테고리 선택전 완료');
    renderResult(lastResult);
  }

  // ------------------------------------------------------------------------
  // 결과 화면 + 바로 이어서 할 일
  // ------------------------------------------------------------------------
  function resultCats(result) {
    const seen = new Map();
    result.history.forEach((h) => {
      const c = h.cat || result.cat;
      if (c && !seen.has(c.key)) seen.set(c.key, c);
    });
    return Array.from(seen.values());
  }

  function resultBrands(result) {
    const seen = new Map();
    const add = (catKey, b) => {
      if (!catKey || !b) return;
      const k = bmKey(catKey, b.id);
      if (!seen.has(k)) seen.set(k, { cat: catKey, b });
    };
    result.history.forEach((h) => {
      if (result.mode === 'battle') {
        add(h.cat.key, h.player);
        add(h.cat.key, h.rival);
      } else {
        add(result.cat.key, h.chosen);
        add(result.cat.key, h.other);
      }
    });
    return Array.from(seen.values()).slice(0, 10);
  }

  function resultBriefText(result) {
    return result.mode === 'battle' ? buildBattleBrief(resultCats(result)) : buildCategoryBrief(result.cat.key);
  }

  function nextActionsHtml(result) {
    const cats = resultCats(result);
    const brands = resultBrands(result);
    const brief = resultBriefText(result);
    const catLinks = cats
      .slice(0, 5)
      .map((c) => `<a href="cat/${esc(c.key)}/index.html">${esc(c.name_ko)} 상위 15개 격차·추격 표</a>`)
      .join('');
    const brandLinks = brands
      .slice(0, 4)
      .map(({ cat, b }) => `<a href="brand/${esc(b.id)}/index.html">${esc(b.name)} 브랜드 페이지</a>`)
      .join('');
    const srcLinks = cats
      .slice(0, 5)
      .map((c) => `<a href="${esc(c.url)}" target="_blank" rel="noopener">GenRank.com ${esc(c.name_ko)} 원문</a>`)
      .join('');
    return `<section class="next-actions" aria-labelledby="nextActionsTitle">
      <h3 id="nextActionsTitle" class="na-title">바로 이어서 할 일</h3>
      <div class="na-grid">
        <div class="na-card">
          <h4><span aria-hidden="true">①</span> 내 브랜드 북마크 저장</h4>
          <p>이번 판에 나온 브랜드를 북마크하면 홈의 '내 브랜드 북마크'에서 다음 주 점수·순위 변화를 바로 봅니다.</p>
          <div class="bm-chips">${brands.map(({ cat, b }) => bmButton(cat, b)).join('')}</div>
        </div>
        <div class="na-card">
          <h4><span aria-hidden="true">②</span> 1분 브리핑 문구 원클릭 복사</h4>
          <textarea id="resultBriefText" class="brief-text" readonly rows="4">${esc(brief)}</textarea>
          <div class="share-actions">
            <button class="btn btn-primary" type="button" data-act="copy-brief" data-target="resultBriefText" data-status="resultBriefCopyStatus">1분 브리핑 문구 복사</button>
            <span class="copy-status" id="resultBriefCopyStatus" role="status" aria-live="polite"></span>
          </div>
        </div>
        <div class="na-card">
          <h4><span aria-hidden="true">③</span> 상세 비교 · 원문 확인 · 다른 업종 비교</h4>
          <div class="na-links">
            ${catLinks}${brandLinks}${srcLinks}
            <button class="link-btn" type="button" data-act="briefpick">다른 업종 바로 비교하기 →</button>
            <button class="link-btn" type="button" data-act="brief-cat" data-cat="${esc(cats[0] ? cats[0].key : '')}">이 업종 1분 판도 브리핑 열기 →</button>
          </div>
        </div>
      </div>
    </section>`;
  }

  function renderResult(result) {
    const scr = $('#screen-result');
    const g = result.grade;
    const isBattle = result.mode === 'battle';

    const stats = isBattle
      ? `<span>전적 <b>${result.wins}승 ${result.losses}패</b></span><span>남은 체력 <b>${result.hpP}</b> / 100</span><span>최고 연승 <b>${result.maxStreak}</b></span><span>크리티컬 <b>${result.crits}</b></span>`
      : `<span>정답 <b>${result.correct}</b> / ${result.total}</span><span>최고 연속 정답 <b>${result.maxCombo}</b></span><span>남은 하트 <b>${result.hearts}</b></span>`;

    let rows;
    if (isBattle) {
      rows = result.history
        .map((h, i) => {
          const mark = h.winner === 'player' ? '勝' : h.winner === 'rival' ? '敗' : '和';
          const cls = h.winner === 'player' ? 'win' : h.winner === 'rival' ? 'lose' : 'draw';
          const note = `점수 차 ${f2(Math.abs(h.diff))} · ${h.tactic.name}${h.crit ? ' · 크리티컬' : ''} · 데미지 ${h.dmg} · 내 카드 ${h.player.rank}위 / 라이벌 ${h.rival.rank}위`;
          return `<li class="summary-row">
            <span class="sr-mark ${cls}" aria-hidden="true">${mark}</span>
            <div class="sr-main">
              <div class="sr-cat">제${i + 1}라운드 · ${esc(h.cat.name_ko)} · 측정 주 ${esc(h.cat.week_start || state.week)}</div>
              <div class="sr-pair">${esc(h.player.name)} ${f2(h.player.score)}<span class="vs">vs</span>${esc(h.rival.name)} ${f2(h.rival.score)}</div>
              <div class="sr-note">${note} · 출처: GenRank.com · <a href="${esc(h.cat.url)}" target="_blank" rel="noopener">${esc(h.cat.name_ko)} 원문</a> · <a href="${esc(h.player.url)}" target="_blank" rel="noopener">내 카드</a> · <a href="${esc(h.rival.url)}" target="_blank" rel="noopener">라이벌 카드</a></div>
            </div>
          </li>`;
        })
        .join('');
    } else {
      rows = result.history
        .map((h, i) => {
          const mark = h.ok ? '正' : '誤';
          const cls = h.ok ? 'win' : 'lose';
          return `<li class="summary-row">
            <span class="sr-mark ${cls}" aria-hidden="true">${mark}</span>
            <div class="sr-main">
              <div class="sr-cat">문제 ${i + 1} · ${esc(result.cat.name_ko)} · 측정 주 ${esc(result.cat.week_start || state.week)}</div>
              <div class="sr-pair">${esc(h.chosen.name)} ${f2(h.chosen.score)}<span class="vs">vs</span>${esc(h.other.name)} ${f2(h.other.score)}</div>
              <div class="sr-note">${h.ok ? '정답' : '오답'} — 점수 차 ${f2(Math.abs(h.chosen.score - h.other.score))} · ${esc(h.chosen.name)} ${h.chosen.rank}위 / ${esc(h.other.name)} ${h.other.rank}위 · 출처: GenRank.com · <a href="${esc(h.chosen.url)}" target="_blank" rel="noopener">${esc(h.chosen.name)} 원문</a> · <a href="${esc(h.other.url)}" target="_blank" rel="noopener">${esc(h.other.name)} 원문</a></div>
            </div>
          </li>`;
        })
        .join('');
    }

    const actions = isBattle
      ? `<button class="btn btn-primary" type="button" data-act="battle">다시 도전 — 새 5라운드</button>
         <button class="btn" type="button" data-act="duelpick">카테고리 선택전</button>
         <button class="btn btn-ghost" type="button" data-act="home">첫 화면</button>`
      : `<button class="btn btn-primary" type="button" data-act="retry-duel">같은 업종 다시 도전</button>
         <button class="btn" type="button" data-act="duelpick">다른 업종 고르기</button>
         <button class="btn" type="button" data-act="battle">5라운드 판도 대결</button>
         <button class="btn btn-ghost" type="button" data-act="home">첫 화면</button>`;

    scr.innerHTML = `
      <div class="result-head">
        <p class="result-kicker">${isBattle ? '5라운드 판도 대결 · 최종 결과' : '도전! 카테고리 선택전 · 최종 결과'} · 측정 주 ${esc(state.week)}</p>
        <h2 class="result-outcome ${result.outcome}">${esc(result.outcomeLabel)}</h2>
      </div>
      <div class="grade-box">
        <div class="grade-seal" aria-hidden="true">${g.hanja}</div>
        <p class="grade-tier">${esc(g.tier)} · 108성 호걸 등급</p>
        <p class="grade-title">${esc(g.title)}</p>
        <p class="grade-desc">${esc(g.desc)}</p>
        <div class="result-stats">${stats}</div>
      </div>

      <h3 class="summary-title">한 판 돌아보기 <span>${isBattle ? '5라운드 · 실제 GenRank.com 점수' : result.cat.name_ko + ' · 실제 GenRank.com 점수'}</span></h3>
      <ol class="summary-list">${rows}</ol>

      <div class="share-box">
        <label for="shareText">결과 공유 문구 — 복사해서 친구에게 보내 보세요</label>
        <textarea id="shareText" readonly rows="6">${esc(buildShareText(result))}</textarea>
        <div class="share-actions">
          <button class="btn" type="button" data-act="copy-share">결과 문구 복사</button>
          <span class="copy-status" id="copyStatus" role="status" aria-live="polite"></span>
        </div>
      </div>

      ${nextActionsHtml(result)}

      <div class="result-actions">${actions}</div>`;

    showScreen('screen-result');
    syncBookmarkButtons();
    const h = $('.result-outcome', scr);
    if (h) {
      h.setAttribute('tabindex', '-1');
      h.focus({ preventScroll: true });
    }
  }

  function buildShareText(result) {
    const lines = [];
    if (result.mode === 'battle') {
      lines.push('【온닮이 랭크 대전】 5라운드 판도 대결');
      lines.push(`결과: ${result.outcomeLabel} · 등급 ${result.grade.tier} ${result.grade.title}`);
      lines.push(`전적 ${result.wins}승 ${result.losses}패 · 남은 체력 ${result.hpP}/100 · 최고 연승 ${result.maxStreak} · 크리티컬 ${result.crits}`);
      result.history.forEach((h, i) => {
        const w = h.winner === 'player' ? '승' : h.winner === 'rival' ? '패' : '무';
        lines.push(`${i + 1}라운드 ${h.cat.name_ko}: ${h.player.name} ${f2(h.player.score)} vs ${h.rival.name} ${f2(h.rival.score)} → ${w} (데미지 ${h.dmg})`);
      });
    } else {
      lines.push('【온닮이 랭크 대전】 도전! 카테고리 선택전');
      lines.push(`카테고리: ${result.cat.name_ko} · ${result.total}문제 중 ${result.correct}문제 정답`);
      lines.push(`등급: ${result.grade.tier} ${result.grade.title} · 최고 연속 정답 ${result.maxCombo} · 남은 하트 ${result.hearts}`);
      result.history.forEach((h, i) => {
        lines.push(`${i + 1}번 ${h.ok ? '정답' : '오답'}: ${h.chosen.name} ${f2(h.chosen.score)} vs ${h.other.name} ${f2(h.other.score)}`);
      });
    }
    lines.push(`데이터 출처: GenRank.com · 측정 주 ${state.week} (방법론 v${state.method})`);
    lines.push(`${SITE}/`);
    return lines.join('\n');
  }

  async function copyTextarea(ta) {
    if (!ta) return false;
    let ok = false;
    try {
      await navigator.clipboard.writeText(ta.value);
      ok = true;
    } catch (e) {
      ok = false;
    }
    if (!ok) {
      try {
        ta.focus();
        ta.select();
        ok = document.execCommand('copy');
      } catch (e) {
        ok = false;
      }
    }
    return ok;
  }

  async function copyShare() {
    const ta = $('#shareText');
    const status = $('#copyStatus');
    if (!ta) return;
    const ok = await copyTextarea(ta);
    if (status) {
      status.textContent = ok ? '복사되었습니다. 원하는 곳에 붙여넣으세요.' : '자동 복사가 막혔습니다. 위 문구를 길게 눌러 직접 복사해 주세요.';
    }
  }

  async function copyBrief(btn) {
    const ta = document.getElementById(btn.dataset.target || 'briefText');
    const status = document.getElementById(btn.dataset.status || 'briefCopyStatus');
    if (!ta) return;
    const ok = await copyTextarea(ta);
    if (status) {
      status.textContent = ok
        ? '복사되었습니다. 메신저·문서에 붙여넣으면 출처(GenRank.com)와 링크까지 함께 갑니다.'
        : '자동 복사가 막혔습니다. 위 문구를 길게 눌러 직접 복사해 주세요.';
    }
  }

  // ------------------------------------------------------------------------
  // 점수 카운트 업
  // ------------------------------------------------------------------------
  function animateScore(el, target, fmt, duration = 650) {
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce || !isFinite(target)) {
      el.textContent = fmt(target);
      return;
    }
    const start = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const e = 1 - Math.pow(1 - t, 3);
      el.textContent = fmt(target * e);
      if (t < 1) requestAnimationFrame(step);
      else el.textContent = fmt(target);
    };
    requestAnimationFrame(step);
  }

  // ------------------------------------------------------------------------
  // 이벤트 위임
  // ------------------------------------------------------------------------
  document.addEventListener('click', (e) => {
    const watchBtn = e.target.closest('.watch-btn');
    if (watchBtn) {
      toggleWatch(watchBtn.dataset.watchCat);
      return;
    }
    const bmBtn = e.target.closest('.bm-btn');
    if (bmBtn) {
      toggleBookmark(bmBtn.dataset.bmCat, bmBtn.dataset.bmId, bmBtn.dataset.bmName, bmBtn.dataset.bmScore);
      return;
    }
    const hit = e.target.closest('.brand-hit[data-cat]');
    if (hit && state.byKey.has(hit.dataset.cat)) {
      openBrief(hit.dataset.cat);
      return;
    }
    const pickCat = e.target.closest('.pick-btn[data-cat]');
    if (pickCat && state.byKey.has(pickCat.dataset.cat)) {
      const inDuelPick = pickCat.closest('#screen-duelpick');
      if (inDuelPick) startDuel(state.byKey.get(pickCat.dataset.cat));
      else openBrief(pickCat.dataset.cat);
      return;
    }
    const t = e.target.closest('[data-act]');
    if (!t) return;
    const act = t.dataset.act;
    if (act === 'home') {
      showScreen('screen-title');
    } else if (act === 'battle' || act === 'retry-battle') {
      startBattle();
    } else if (act === 'briefpick') {
      showBriefPick();
    } else if (act === 'brief-reset') {
      showBriefPick('');
    } else if (act === 'brief-cat' && t.dataset.cat && state.byKey.has(t.dataset.cat)) {
      openBrief(t.dataset.cat);
    } else if (act === 'duelpick') {
      showDuelPick();
    } else if (act === 'duel-cat' && t.dataset.cat && state.byKey.has(t.dataset.cat)) {
      startDuel(state.byKey.get(t.dataset.cat));
    } else if (act === 'retry-duel' && lastResult && lastResult.mode === 'duel') {
      startDuel(lastResult.cat);
    } else if (act === 'battle-next') {
      battleNext();
    } else if (act === 'battle-finish') {
      finishBattle();
    } else if (act === 'duel-next') {
      duelNext();
    } else if (act === 'copy-share') {
      copyShare();
    } else if (act === 'copy-brief') {
      copyBrief(t);
    } else if (act === 'stamp') {
      markStamp('직접 확인');
    } else if (act === 'watch-remove') {
      toggleWatch(t.dataset.watchCat);
    } else if (act === 'bm-remove') {
      const found = findBrand(t.dataset.bmCat, t.dataset.bmId);
      toggleBookmark(t.dataset.bmCat, t.dataset.bmId, found ? found.brand.name : '', found ? found.brand.score : 0);
    } else if (act === 'retry-load') {
      init();
    }
  });

  document.addEventListener('input', (e) => {
    if (e.target && e.target.id === 'briefSearch') renderBriefPickList(e.target.value);
  });
  document.addEventListener('submit', (e) => {
    if (e.target && e.target.classList && e.target.classList.contains('brief-search')) e.preventDefault();
  });
  document.addEventListener('click', (e) => {
    if (e.target && e.target.id === 'briefSearchClear') {
      const inp = $('#briefSearch');
      if (inp) {
        inp.value = '';
        inp.focus();
      }
      renderBriefPickList('');
    }
  });

  // ------------------------------------------------------------------------
  // 부트
  // ------------------------------------------------------------------------
  const btnBattle = document.getElementById('btnBattle');
  const btnBrief = document.getElementById('btnBrief');
  const btnDuelPick = document.getElementById('btnDuelPick');
  const btnRetryLoad = document.getElementById('btnRetryLoad');
  if (btnBattle) btnBattle.addEventListener('click', () => state.data && startBattle());
  if (btnBrief) btnBrief.addEventListener('click', () => state.data && showBriefPick());
  if (btnDuelPick) btnDuelPick.addEventListener('click', () => state.data && showDuelPick());
  if (btnRetryLoad) btnRetryLoad.addEventListener('click', () => init());

  // v3.0 플래너(assets/js/planner.js)와 상태·함수를 공유하는 공개 핸들
  window.OndarmiRankBattle = {
    version: VERSION,
    site: SITE,
    onReady,
    showScreen,
    toast,
    storeGet,
    storeSet,
    syncBookmarkButtons,
    isBookmarked,
    toggleBookmark,
    bmButton,
    getCat,
    getIns,
    f2,
    getState: () => state,
  };

  init();
})();
