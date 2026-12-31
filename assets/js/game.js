/* ==========================================================================
   온닮이 랭크 대전 · game.js
   모든 카드·점수·순위는 data/genrank_snapshot.json (GenRank.com API v2 실응답)에서만 읽는다.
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

  const TACTICS = {
    attack: {
      id: 'attack',
      name: '기세 몰기',
      mark: '선택됨',
      winMul: 1.5,
      loseMul: 1.25,
      keepStreak: false,
      desc: '이기면 데미지 <b>×1.5</b> · 지면 피해 <b>×1.25</b>',
    },
    defend: {
      id: 'defend',
      name: '방어 예측',
      mark: '선택됨',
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
    cats: [],
    byKey: new Map(),
    week: '',
    prevWeek: '',
    method: '',
    fetchedDate: '',
  };

  let battle = null;
  let duel = null;
  let lastResult = null;

  // ------------------------------------------------------------------------
  // 화면 전환
  // ------------------------------------------------------------------------
  const SCREENS = ['screen-title', 'screen-battle', 'screen-result', 'screen-duelpick', 'screen-duel', 'screen-error'];

  function showScreen(id) {
    SCREENS.forEach((s) => {
      const el = document.getElementById(s);
      if (el) el.hidden = s !== id;
    });
    const rk = document.getElementById('rankings');
    if (rk) rk.hidden = !(id === 'screen-title' || id === 'screen-error');
    window.scrollTo(0, 0);
  }

  function disableTitleButtons(disabled) {
    ['btnBattle', 'btnDuelPick'].forEach((id) => {
      const b = document.getElementById(id);
      if (b) b.disabled = disabled;
    });
  }

  // ------------------------------------------------------------------------
  // 데이터 로딩 (실패 시 오류 화면 + 재시도)
  // ------------------------------------------------------------------------
  async function init() {
    disableTitleButtons(true);
    const foot = $('#titleFoot');
    if (foot && !foot.dataset.ready) foot.setAttribute('data-loading', '1');
    try {
      let res;
      try {
        res = await fetch('./data/genrank_snapshot.json', { cache: 'no-cache' });
      } catch (e) {
        throw new Error('스냅샷 파일에 연결하지 못했습니다. (오프라인이거나 data/genrank_snapshot.json 이 없습니다)');
      }
      if (!res.ok) throw new Error('스냅샷 응답 오류 (HTTP ' + res.status + ')');
      let data;
      try {
        data = await res.json();
      } catch (e) {
        throw new Error('스냅샷 JSON을 해석하지 못했습니다.');
      }
      if (!data || !Array.isArray(data.categories) || data.categories.length === 0) {
        throw new Error('스냅샷에 카테고리가 없습니다.');
      }
      const cats = data.categories.filter(
        (c) => c && typeof c.key === 'string' && c.name_ko && Array.isArray(c.rankings) && c.rankings.length >= 15
      );
      if (cats.length === 0) throw new Error('대전에 쓸 수 있는 카테고리(카드 15장 이상)가 없습니다.');

      state.data = data;
      state.cats = cats;
      state.byKey = new Map(cats.map((c) => [c.key, c]));
      state.week = data.week_start || '';
      state.prevWeek = data.previous_week || '';
      state.method = data.methodology_version || '';
      state.fetchedDate = (data.fetched_at || '').slice(0, 10);

      disableTitleButtons(false);
      if (foot) {
        foot.dataset.ready = '1';
        foot.removeAttribute('data-loading');
      }
      routeFromQuery();
    } catch (err) {
      showError(err);
    }
  }

  function showError(err) {
    const scr = $('#screen-error');
    const msg = err && err.message ? err.message : String(err || '알 수 없는 오류');
    scr.innerHTML = `
      <div class="error-box" role="alert">
        <div class="error-seal" aria-hidden="true">!</div>
        <h2 class="error-title">GenRank 데이터를 불러오지 못했습니다</h2>
        <p class="error-detail">${esc(msg)}<br>잠시 뒤 다시 시도해 주세요. 문제가 계속되면 data/genrank_snapshot.json 이 정상 배포되었는지 확인해 주세요.</p>
        <div class="error-actions">
          <button class="btn btn-primary" type="button" data-act="retry-load">다시 시도</button>
          <a class="btn btn-ghost" href="#rankings">이번 주 랭킹 보기</a>
        </div>
      </div>`;
    showScreen('screen-error');
  }

  function routeFromQuery() {
    const p = new URLSearchParams(location.search);
    const catKey = p.get('cat');
    const mode = p.get('mode');
    if (mode === 'duel' && catKey && state.byKey.has(catKey)) return startDuel(state.byKey.get(catKey));
    if (mode === 'battle') return startBattle();
    if (mode === 'duel') return showDuelPick();
    showScreen('screen-title');
  }

  // ------------------------------------------------------------------------
  // 모드 A · 5라운드 대장전
  // ------------------------------------------------------------------------
  function samplePool(cat) {
    // 상위 15장에서 1~4위 1장, 5~8위 1장, 9~15위 2장 (서로 다른 브랜드)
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
      battle.streak >= 1
        ? ` 지금 <b>${battle.streak}연승</b> — 이번 판을 이기면 ${battle.streak >= 3 ? '최대 ' : ''}연승 콤보가 붙습니다.`
        : '';
    $('#battleStage').innerHTML = `
      <div class="cat-banner">
        <div class="cat-banner-left">
          <span class="cat-rd">제 ${battle.round + 1} 라운드 / ${battle.total}</span>
          <h2 class="cat-name">${esc(cat.name_ko)}</h2>
          <span class="cat-count">GenRank AI 6곳 종합 · 상위 15장 중 4장 · 측정 주 ${esc(state.week)}</span>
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
    else if (isLose && rec.keptStreak && rec.streakBefore >= 1)
      banner = `<span class="verdict-banner">방어 예측 — ${rec.streakBefore}연승 유지</span>`;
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
        <ul class="breakdown">${breakdown}</ul>
        <p class="why">${why}</p>
        <p class="reveal-src">출처: GenRank.com · 측정 주 ${esc(cat.week_start || state.week)} (방법론 v${esc(state.method)}) · <a href="${esc(cat.url)}" target="_blank" rel="noopener">${esc(cat.name_ko)} 카테고리 원문</a></p>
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
          .map(
            (c, i) => `
          <button class="pick-btn" type="button" data-cat="${esc(c.key)}" data-idx="${i + 1}">
            <span class="pick-name">${esc(c.name_ko)}</span>
            <span class="pick-meta">브랜드 ${i18n(c.total)}곳 · 질문 ${c.questions ?? '-'}개 · 상위 ${c.rankings.length}개 수록</span>
          </button>`
          )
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
      const d = 1 + Math.floor(Math.random() * 6); // 순위 차 1~6위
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
    duel = {
      cat,
      total: 5,
      qIndex: 0,
      hearts: 3,
      correct: 0,
      combo: 0,
      maxCombo: 0,
      questions: makeDuelQuestions(cat),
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
              ? `<span class="duel-card-score" data-target="${b.score}">${f2(b.score)}</span>점 · 이 카테고리 ${b.rank}위`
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
      <p class="duel-cat">${esc(d.cat.name_ko)}</p>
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
    const gap = Math.abs(h.chosen.score - h.other.score);
    const isFinal = duel.qIndex + 1 >= duel.total || duel.hearts === 0;
    return `<div class="duel-verdict" role="status">
      <div>${h.ok ? '<span class="v-ok">정답!</span>' : '<span class="v-no">오답</span>'} <b>${esc(h.chosen.name)}</b> ${f2(h.chosen.score)}점 vs <b>${esc(h.other.name)}</b> ${f2(h.other.score)}점 — 점수 차 ${f2(gap)}점.</div>
      <div>GenRank.com <b>${esc(cat.name_ko)}</b> 랭킹 순위 — ${esc(h.chosen.name)} ${h.chosen.rank}위 · ${esc(h.other.name)} ${h.other.rank}위. 출처: GenRank.com · 측정 주 ${esc(cat.week_start || state.week)} · <a href="${esc(h.chosen.url)}" target="_blank" rel="noopener">${esc(h.chosen.name)} 원문</a> · <a href="${esc(h.other.url)}" target="_blank" rel="noopener">${esc(h.other.name)} 원문</a> · <a href="${esc(cat.url)}" target="_blank" rel="noopener">${esc(cat.name_ko)} 랭킹 원문</a></div>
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
    const grade =
      c >= 5 ? GRADES[0] : c >= 4 ? GRADES[2] : c >= 3 ? GRADES[3] : c >= 2 ? GRADES[4] : GRADES[5];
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
    renderResult(lastResult);
  }

  // ------------------------------------------------------------------------
  // 결과 화면
  // ------------------------------------------------------------------------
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
      : `<button class="btn btn-primary" type="button" data-act="retry-duel">같은 카테고리 다시 도전</button>
         <button class="btn" type="button" data-act="duelpick">다른 카테고리 고르기</button>
         <button class="btn btn-ghost" type="button" data-act="battle">5라운드 대장전</button>`;

    scr.innerHTML = `
      <div class="result-head">
        <p class="result-kicker">${isBattle ? '5라운드 대장전 · 최종 결과' : '도전! 카테고리 선택전 · 최종 결과'} · 측정 주 ${esc(state.week)}</p>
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

      <div class="result-actions">${actions}</div>`;

    showScreen('screen-result');
    const h = $('.result-outcome', scr);
    if (h) {
      h.setAttribute('tabindex', '-1');
      h.focus({ preventScroll: true });
    }
  }

  function buildShareText(result) {
    const lines = [];
    if (result.mode === 'battle') {
      lines.push('【온닮이 랭크 대전】 5라운드 대장전');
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

  async function copyShare() {
    const ta = $('#shareText');
    const status = $('#copyStatus');
    if (!ta) return;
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
    if (status) {
      status.textContent = ok ? '복사되었습니다. 원하는 곳에 붙여넣으세요.' : '자동 복사가 막혔습니다. 위 문구를 길게 눌러 직접 복사해 주세요.';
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
    const pickCat = e.target.closest('.pick-btn[data-cat]');
    if (pickCat && state.byKey.has(pickCat.dataset.cat)) {
      startDuel(state.byKey.get(pickCat.dataset.cat));
      return;
    }
    const t = e.target.closest('[data-act]');
    if (!t) return;
    const act = t.dataset.act;
    if (act === 'home') {
      showScreen('screen-title');
    } else if (act === 'battle' || act === 'retry-battle') {
      startBattle();
    } else if (act === 'duelpick') {
      showDuelPick();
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
    } else if (act === 'retry-load') {
      init();
    }
  });

  // ------------------------------------------------------------------------
  // 부트
  // ------------------------------------------------------------------------
  const btnBattle = document.getElementById('btnBattle');
  const btnDuelPick = document.getElementById('btnDuelPick');
  if (btnBattle) btnBattle.addEventListener('click', () => state.data && startBattle());
  if (btnDuelPick) btnDuelPick.addEventListener('click', () => state.data && showDuelPick());

  init();
})();
