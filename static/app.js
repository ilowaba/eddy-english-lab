/* Eddy's English Lab — single-page frontend (vanilla JS, no external libraries).
 *
 * Routes (hash based):
 *   #/                     home (role choice)
 *   #/kid                  Eddy's day list + dad's feedback
 *   #/kid/day/:id          day detail (3 steps)
 *   #/kid/day/:id/:step    step player (words | order | chunks)
 *   #/dad                  dad login (when no token) or dashboard
 *   #/dad/:tab             progress | test | manage | settings
 */
(() => {
  'use strict';

  const app = document.getElementById('app');
  const toastEl = document.getElementById('toast');
  const modalRoot = document.getElementById('modal-root');

  const STEP_ORDER = ['words', 'order', 'chunks'];
  const STEP_META = {
    words: { num: 1, name: '단어 훈련', en: 'Word Lab', icon: '🔤', color: 'blue' },
    order: { num: 2, name: '어순 조립', en: 'Sentence Builder', icon: '🧩', color: 'orange' },
    chunks: { num: 3, name: '직독직해', en: 'Chunk Reading', icon: '📖', color: 'green' },
  };
  const STATUS_META = {
    not_started: { label: '미시작', cls: 'badge-gray' },
    in_progress: { label: '진행중', cls: 'badge-yellow' },
    completed: { label: '완료', cls: 'badge-green' },
  };

  // ---------------------------------------------------------------------------
  // Small helpers
  // ---------------------------------------------------------------------------

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function shuffle(arr) {
    const a = arr.slice();
    for (let i = a.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  }

  function shuffleDifferent(arr) {
    if (arr.length < 2) return arr.slice();
    const orig = arr.join('\u0001');
    for (let k = 0; k < 25; k += 1) {
      const s = shuffle(arr);
      if (s.join('\u0001') !== orig) return s;
    }
    return shuffle(arr);
  }

  function shuffleObjects(arr, key) {
    if (arr.length < 2) return arr.slice();
    for (let k = 0; k < 25; k += 1) {
      const s = shuffle(arr);
      if (s.some((item, i) => item[key] !== arr[i][key])) return s;
    }
    return arr.slice().reverse();
  }

  function fmtDate(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    return d.toLocaleString('ko-KR', {
      timeZone: 'Asia/Seoul', month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit',
    });
  }

  function splitHint(hint) {
    return String(hint || '').split('+').map((x) => x.trim()).filter(Boolean);
  }

  function val(form, key) {
    const field = form.querySelector(`[name="${key}"]`);
    return field ? String(field.value || '').trim() : '';
  }

  function el(sel, root = app) { return root.querySelector(sel); }

  let toastTimer = null;
  function toast(message, ms = 2800) {
    toastEl.textContent = message;
    toastEl.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove('show'), ms);
  }

  // --- speech (Web Speech API, en-US) ----------------------------------------

  let voices = [];
  function refreshVoices() {
    try {
      voices = ('speechSynthesis' in window) ? window.speechSynthesis.getVoices() : [];
    } catch (e) { voices = []; }
  }
  if ('speechSynthesis' in window) {
    refreshVoices();
    try { window.speechSynthesis.onvoiceschanged = refreshVoices; } catch (e) { /* ignore */ }
  }

  function speak(text, rate = 0.9) {
    if (!text) return;
    if (!('speechSynthesis' in window) || typeof window.SpeechSynthesisUtterance === 'undefined') {
      toast('이 브라우저에서는 소리를 들을 수 없어요');
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utter = new window.SpeechSynthesisUtterance(String(text));
      utter.lang = 'en-US';
      utter.rate = rate;
      utter.pitch = 1.0;
      const voice = voices.find((v) => (v.lang || '').toLowerCase() === 'en-us')
        || voices.find((v) => (v.lang || '').toLowerCase().startsWith('en'));
      if (voice) utter.voice = voice;
      window.speechSynthesis.speak(utter);
    } catch (e) { /* ignore speech errors */ }
  }

  // --- API --------------------------------------------------------------------

  async function api(path, opts = {}) {
    const { method = 'GET', body, dad = false } = opts;
    const headers = { Accept: 'application/json' };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (dad && state.dadToken) headers['X-Dad-Token'] = state.dadToken;
    let res;
    try {
      res = await fetch(path, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      const err = new Error('서버에 연결할 수 없어요. 인터넷 연결을 확인해 주세요.');
      err.status = 0;
      throw err;
    }
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) {
      const err = new Error((data && data.message) || `요청을 처리하지 못했어요 (${res.status})`);
      err.status = res.status;
      err.code = data && data.error;
      throw err;
    }
    return data;
  }

  // ---------------------------------------------------------------------------
  // State
  // ---------------------------------------------------------------------------

  const TOKEN_KEY = 'eddy_dad_token';
  let dadToken = '';
  try { dadToken = localStorage.getItem(TOKEN_KEY) || ''; } catch (e) { dadToken = ''; }

  const state = {
    dadToken,
    curriculum: null,
    currentDay: null,
    dadOverview: null,
    activeTest: null,
    testIndex: null,
    testScope: null,
    testCount: '',
    testShuffle: true,
  };

  function setDadToken(token) {
    state.dadToken = token || '';
    try {
      if (token) localStorage.setItem(TOKEN_KEY, token);
      else localStorage.removeItem(TOKEN_KEY);
    } catch (e) { /* ignore */ }
  }

  let navSeq = 0;
  let stepSession = null;
  let loginKeyHandler = null;
  let gradingBusy = false;

  function currentParts() {
    let h = location.hash || '';
    if (h.startsWith('#')) h = h.slice(1);
    return h.split('/').filter(Boolean);
  }

  function navigate(hash) {
    if (location.hash === hash) route();
    else location.hash = hash;
  }

  function screenWrap(inner, cls = 'kid') {
    return `<div class="screen ${cls}">${inner}</div>`;
  }

  function stopStepSession() {
    if (stepSession && Array.isArray(stepSession.timers)) {
      stepSession.timers.forEach((id) => clearTimeout(id));
    }
    stepSession = null;
  }

  function later(session, fn, ms) {
    const id = setTimeout(() => {
      if (stepSession === session) fn();
    }, ms);
    if (session && Array.isArray(session.timers)) session.timers.push(id);
  }

  function cleanupLoginKeyHandler() {
    if (loginKeyHandler) {
      window.removeEventListener('keydown', loginKeyHandler);
      loginKeyHandler = null;
    }
  }

  // ---------------------------------------------------------------------------
  // Router
  // ---------------------------------------------------------------------------

  async function route() {
    const seq = (navSeq += 1);
    cleanupLoginKeyHandler();
    stopStepSession();
    closeModal();
    const parts = currentParts();
    try {
      if (parts.length === 0) {
        renderHome();
      } else if (parts[0] === 'kid') {
        if (parts.length === 1) await renderKidDays(seq);
        else if (parts[1] === 'day' && parts[2] && !parts[3]) await renderKidDay(parts[2], seq);
        else if (parts[1] === 'day' && parts[2] && parts[3]) await renderKidStep(parts[2], parts[3], seq);
        else navigate('#/kid');
      } else if (parts[0] === 'dad') {
        await renderDadHome(parts[1] || 'progress', seq);
      } else {
        navigate('#/');
      }
    } catch (err) {
      if (seq !== navSeq) return;
      console.error(err);
      renderErrorView(err);
    }
  }

  function renderErrorView(err) {
    const status = err && err.status;
    app.innerHTML = screenWrap(`
      <div class="error-card">
        <div class="empty-emoji">😵</div>
        <h2>앗, 문제가 생겼어요</h2>
        <p>${status === 404 ? '요청한 내용을 찾을 수 없어요.' : '연결을 확인하고 다시 시도해 주세요.'}</p>
        <p class="muted">${esc(err && err.message ? err.message : '')}</p>
        <div class="nav-row">
          <button type="button" class="btn btn-ghost" data-go="#/">홈으로</button>
          <button type="button" class="btn btn-primary" id="retry-route">다시 시도 ↻</button>
        </div>
      </div>`);
    el('#retry-route')?.addEventListener('click', () => route());
  }

  // ---------------------------------------------------------------------------
  // Home
  // ---------------------------------------------------------------------------

  function renderHome() {
    document.body.classList.remove('dad-mode');
    app.innerHTML = screenWrap(`
      <header class="home-hero">
        <div class="hero-badge">🎓 English Lab</div>
        <h1>Eddy's <span>English</span> Lab</h1>
        <p class="hero-sub">단어 → 어순 → 직독직해로<br>영어 문장이 술술 읽히는 연구소!</p>
      </header>
      <div class="role-grid">
        <button type="button" class="role-card role-kid" data-go="#/kid">
          <div class="role-emoji">👦</div>
          <div class="role-title">Eddy 학습 모드</div>
          <div class="role-desc">오늘의 영어 퀘스트를 시작해요!</div>
          <div class="role-cta" id="home-mission">학습 불러오는 중…</div>
        </button>
        <button type="button" class="role-card role-dad" data-go="#/dad/progress">
          <div class="role-emoji">👨</div>
          <div class="role-title">아빠 대시보드</div>
          <div class="role-desc">진도 확인 · 1:1 테스트 · 학습 세트 추가</div>
          <div class="role-cta">🔒 PIN으로 들어가기</div>
        </button>
      </div>
      <p class="home-foot">아들과 아빠가 각자 기기에서 접속해도 같은 진도가 보여요 👍</p>
    `, 'home');

    (async () => {
      try {
        const cur = await api('/api/curriculum');
        const mission = document.getElementById('home-mission');
        if (!mission) return;
        const days = cur.days || [];
        if (!days.length) { mission.textContent = '아직 학습 세트가 없어요'; return; }
        const next = days.find((d) => d.status !== 'completed');
        if (!next) mission.textContent = '모든 Day 완료! 복습하러 가기 🎉';
        else if (next.status === 'in_progress') mission.textContent = `Day ${next.day_number} 이어서 하기 ▶`;
        else mission.textContent = `Day ${next.day_number} 시작하기 ▶`;
      } catch (e) {
        const mission = document.getElementById('home-mission');
        if (mission) mission.textContent = '시작하기 ▶';
      }
    })();
  }

  // ---------------------------------------------------------------------------
  // Eddy — day list
  // ---------------------------------------------------------------------------

  async function renderKidDays(seq) {
    const [cur, fb] = await Promise.all([api('/api/curriculum'), api('/api/feedback')]);
    if (seq !== navSeq) return;
    document.body.classList.remove('dad-mode');
    state.curriculum = cur;
    const days = cur.days || [];
    const completed = days.filter((d) => d.status === 'completed').length;
    const kidName = cur.kid_name || 'Eddy';

    const dayCards = days.length ? days.map((d) => {
      const st = STATUS_META[d.status] || STATUS_META.not_started;
      const miniSteps = STEP_ORDER.map((step) => {
        const r = d.steps[step];
        const meta = STEP_META[step];
        return `<div class="mini-step ${r ? 'done' : ''}">
          <span>${meta.icon} ${meta.name}</span><b>${r ? `${r.score}점` : '—'}</b>
        </div>`;
      }).join('');
      const cta = d.status === 'completed' ? '복습하기 ↻'
        : d.status === 'in_progress' ? '이어서 하기 ▶' : '시작하기 ▶';
      return `
        <button type="button" class="day-card status-${d.status}" data-go="#/kid/day/${d.id}">
          <div class="day-top">
            <span class="day-emoji">${esc(d.emoji)}</span>
            <span class="badge ${st.cls}">${st.label}${d.status === 'completed' ? ' ✓' : ''}</span>
          </div>
          <div class="day-num">DAY ${d.day_number}</div>
          <div class="day-title">${esc(d.title)}</div>
          <div class="day-subtitle">${esc(d.subtitle)}</div>
          <p class="day-desc">${esc(d.description)}</p>
          <div class="day-mini-steps">${miniSteps}</div>
          <div class="day-cta">${cta}</div>
        </button>`;
    }).join('') : `<div class="empty-box big">아직 학습 세트가 없어요.<br>아빠 대시보드의 ‘학습 세트’에서 Day를 추가해 주세요.</div>`;

    const tests = fb.tests || [];
    const fbCards = tests.length ? tests.map((t) => {
      const retryHtml = t.retry_items.length ? `
        <div class="fb-retry">
          <div class="fb-retry-title">🔁 다시 연습할 것</div>
          ${t.retry_items.map((item) => {
            const englishSide = /[A-Za-z]/.test(item.answer) ? item.answer : item.prompt;
            return `<div class="fb-retry-item">
              <span class="fb-retry-tag ${item.item_type === 'word' ? 'word' : 'sentence'}">${item.item_type === 'word' ? '단어' : '문장'}</span>
              <span class="fb-retry-main">${esc(item.prompt)} → <b>${esc(item.answer)}</b></span>
              <button type="button" class="speak-btn small" data-say="${esc(englishSide)}">🔊</button>
            </div>`;
          }).join('')}
        </div>` : '';
      return `
        <div class="feedback-card">
          <div class="fb-head">
            <span class="fb-scope">${esc(t.scope_label)}</span>
            <span class="fb-date">${fmtDate(t.completed_at)}</span>
          </div>
          <div class="fb-scores">
            <span class="chip pass">⭕ 통과 ${t.pass_count}</span>
            <span class="chip retry">❌ 다시 연습 ${t.retry_count}</span>
          </div>
          ${t.dad_note ? `<div class="fb-note">💬 “${esc(t.dad_note)}”</div>` : ''}
          ${retryHtml}
        </div>`;
    }).join('') : `<div class="empty-box">아직 아빠 테스트 기록이 없어요. 열심히 하면 아빠가 칭찬해 줄 거예요!</div>`;

    app.innerHTML = screenWrap(`
      <header class="topbar">
        <button type="button" class="icon-btn" data-go="#/" aria-label="홈으로">←</button>
        <div class="topbar-title">👦 Eddy 학습 모드</div>
        <div class="topbar-right"></div>
      </header>
      <section class="kid-hero">
        <div>
          <h2>안녕, ${esc(kidName)}! 👋</h2>
          <p>단어 → 어순 → 직독직해 순서로 도전해 봐!</p>
        </div>
        <div class="kid-stats"><b>${completed}</b><span>/ ${days.length} 완료</span></div>
      </section>
      <section class="day-grid">${dayCards}</section>
      <section class="feedback-section">
        <h3>📣 아빠가 남긴 한마디</h3>
        ${fbCards}
      </section>
    `);
  }

  async function renderKidDay(dayId, seq) {
    const data = await api(`/api/days/${dayId}`);
    if (seq !== navSeq) return;
    document.body.classList.remove('dad-mode');
    const day = data.day;
    state.currentDay = day;
    const st = STATUS_META[
      STEP_ORDER.every((s) => day.steps[s]) ? 'completed'
        : STEP_ORDER.some((s) => day.steps[s]) ? 'in_progress' : 'not_started'
    ];

    const stepCards = STEP_ORDER.map((step) => {
      const meta = STEP_META[step];
      const r = day.steps[step];
      const countLine = step === 'words' ? `단어 ${day.words.length}개` : `문장 ${day.sentences.length}개`;
      const resultLine = r
        ? `최근 점수 <b>${r.score}점</b> · ${r.correct_count}/${r.total_count} · ${fmtDate(r.completed_at)}${r.attempts > 1 ? ` · ${r.attempts}번 시도` : ''}`
        : '아직 안 했어요';
      return `
        <div class="step-card step-${meta.color} ${r ? 'done' : ''}">
          <div class="step-icon">${meta.icon}</div>
          <div class="step-info">
            <div class="step-kicker">STEP ${meta.num} · ${meta.en}</div>
            <div class="step-name">${meta.name}</div>
            <div class="step-desc">${countLine}</div>
            <div class="step-result">${resultLine}</div>
          </div>
          <button type="button" class="btn ${r ? 'btn-ghost' : 'btn-primary'} step-go" data-go="#/kid/day/${day.id}/${step}">${r ? '다시 풀기 ↻' : '시작 ▶'}</button>
        </div>`;
    }).join('');

    app.innerHTML = screenWrap(`
      <header class="topbar">
        <button type="button" class="icon-btn" data-go="#/kid" aria-label="Day 목록으로">←</button>
        <div class="topbar-title">Day ${day.day_number} · ${esc(day.title)}</div>
        <div class="topbar-right"><span class="badge ${st.cls}">${st.label}</span></div>
      </header>
      <section class="day-hero">
        <div class="day-hero-emoji">${esc(day.emoji)}</div>
        <div>
          <div class="day-hero-kicker">DAY ${day.day_number} · ${esc(day.subtitle)}</div>
          <h2>${esc(day.title)}</h2>
          <p>${esc(day.description)}</p>
        </div>
      </section>
      <div class="step-list">${stepCards}</div>
      <div class="day-tip">💡 <b>STEP 1 → 2 → 3</b> 순서로 하면 문장이 저절로 외워져요! 세 단계를 모두 마치면 이 Day는 완료! 🎉</div>
    `);
  }

  async function renderKidStep(dayId, step, seq) {
    if (!STEP_META[step]) { navigate(`#/kid/day/${dayId}`); return; }
    const data = await api(`/api/days/${dayId}`);
    if (seq !== navSeq) return;
    document.body.classList.remove('dad-mode');
    const day = data.day;
    state.currentDay = day;
    if (step === 'words') startWordLab(day);
    else if (step === 'order') startOrderLab(day);
    else startChunkLab(day);
  }

  function stepHeader(day, step, rightLabel) {
    const meta = STEP_META[step];
    return `
      <header class="topbar">
        <button type="button" class="icon-btn" data-go="#/kid/day/${day.id}" aria-label="Day로 돌아가기">←</button>
        <div class="topbar-title">Step ${meta.num} · ${meta.name}</div>
        <div class="topbar-right mini-label">${esc(rightLabel || '')}</div>
      </header>`;
  }

  function renderEmptyStep(day, step, message) {
    stopStepSession();
    app.innerHTML = screenWrap(`
      ${stepHeader(day, step, '')}
      <div class="empty-state-card">
        <div class="empty-emoji">🪹</div>
        <p>${esc(message)}</p>
        <p class="muted">아빠 대시보드의 ‘➕ 학습 세트’에서 추가할 수 있어요.</p>
        <button type="button" class="btn btn-primary" data-go="#/kid/day/${day.id}">Day로 돌아가기</button>
      </div>`);
  }

  // ---------------------------------------------------------------------------
  // Shared: saving a step result + summary screen
  // ---------------------------------------------------------------------------

  async function saveStepResult(session, payload) {
    session.saved = null;
    session.saveError = '';
    try {
      const res = await api(`/api/days/${session.day.id}/steps/${session.step}/results`, {
        method: 'POST', body: payload,
      });
      session.saved = true;
      session.result = res.result;
      if (res.day_status) session.dayStatus = res.day_status.status;
    } catch (err) {
      session.saved = false;
      session.saveError = err.message || '저장하지 못했어요.';
    }
  }

  function wrongItemHtml(w) {
    if (w.type === 'word') {
      const english = w.en || (w.prompt && /[A-Za-z]/.test(w.prompt) ? w.prompt : '');
      return `<div class="wrong-item">
        <span class="wi-tag blue">단어</span>
        <span class="wi-main"><b>${esc(english)}</b> — ${esc(w.ko || '')}${w.given && w.given !== w.correct ? `<small class="wi-given">내 답: ${esc(w.given)}</small>` : ''}</span>
        ${english ? `<button type="button" class="speak-btn small" data-say="${esc(english)}">🔊</button>` : ''}
      </div>`;
    }
    const isOrder = w.type === 'order';
    return `<div class="wrong-item">
      <span class="wi-tag ${isOrder ? 'orange' : 'green'}">${isOrder ? '어순' : '직독'}</span>
      <span class="wi-main"><b>${esc(w.sentence || '')}</b><small>${esc(w.korean || '')}</small></span>
      <button type="button" class="speak-btn small" data-say="${esc(w.sentence || '')}">🔊</button>
    </div>`;
  }

  function renderStepSummary(s) {
    const day = s.day;
    const meta = STEP_META[s.step];
    const score = s.score;
    const nextIdx = STEP_ORDER.indexOf(s.step) + 1;
    const nextStep = nextIdx < STEP_ORDER.length ? STEP_ORDER[nextIdx] : null;
    let emoji = '🌱';
    let title = '괜찮아요! 다시 하면 더 잘할 수 있어요';
    if (score === 100) { emoji = '🏆'; title = '완벽해요! 만점!'; }
    else if (score >= 80) { emoji = '💪'; title = '정말 잘했어요!'; }
    else if (score >= 50) { emoji = '🌱'; title = '좋아요! 조금만 더!'; }

    let saveLine = '<span class="save-pending">기록 저장 중…</span>';
    if (s.saved === true) saveLine = '<span class="save-ok">✅ 기록을 저장했어요</span>';
    else if (s.saved === false) saveLine = `<span class="save-fail">⚠️ ${esc(s.saveError || '저장하지 못했어요.')}</span>`;

    const wrongs = s.wrong || [];
    app.innerHTML = screenWrap(`
      ${stepHeader(day, s.step, '결과')}
      <div class="summary-card">
        <div class="summary-emoji">${emoji}</div>
        <h2 class="summary-title">${title}</h2>
        <div class="score-ring" style="--pct:${score}">
          <div class="score-num">${score}<small>점</small></div>
        </div>
        <div class="summary-line">${meta.icon} ${meta.name} · 정답 <b>${s.correctCount}</b> / ${s.totalCount}</div>
        <div class="summary-save">${saveLine}</div>
        ${wrongs.length
          ? `<div class="wrong-box"><div class="wrong-title">📝 다시 볼 것 ${wrongs.length}개</div>${wrongs.map(wrongItemHtml).join('')}</div>`
          : '<div class="perfect-box">틀린 문제가 없어요! 완벽해요 🎉</div>'}
        ${s.dayStatus === 'completed' ? `<div class="day-complete-banner">🎉 Day ${day.day_number}의 세 단계를 모두 끝냈어요!</div>` : ''}
        <div class="summary-actions">
          <button type="button" class="btn btn-ghost" id="sum-retry">다시 풀기 ↻</button>
          <button type="button" class="btn btn-ghost" data-go="#/kid/day/${day.id}">Day로 가기</button>
          ${nextStep
            ? `<button type="button" class="btn btn-primary" data-go="#/kid/day/${day.id}/${nextStep}">다음 단계: ${STEP_META[nextStep].name} →</button>`
            : '<button type="button" class="btn btn-primary" data-go="#/kid">다른 Day 보기 →</button>'}
        </div>
      </div>`);

    el('#sum-retry')?.addEventListener('click', () => {
      if (s.step === 'words') startWordLab(day);
      else if (s.step === 'order') startOrderLab(day);
      else startChunkLab(day);
    });
  }

  // ---------------------------------------------------------------------------
  // Step 1 — Word Lab
  // ---------------------------------------------------------------------------

  function buildWordQuestions(words) {
    const questions = [];
    words.forEach((word) => {
      questions.push(makeWordQuestion(word, 'en2ko', words));
      questions.push(makeWordQuestion(word, 'ko2en', words));
    });
    return shuffle(questions);
  }

  function makeWordQuestion(word, direction, words) {
    const isEn2Ko = direction === 'en2ko';
    const prompt = isEn2Ko ? word.en : word.ko;
    const answer = isEn2Ko ? word.ko : word.en;
    const poolAll = words.map((w) => (isEn2Ko ? w.ko : w.en));
    const distractors = shuffle([...new Set(poolAll.filter((x) => x !== answer))]).slice(0, 3);
    return { word, direction, prompt, answer, options: shuffle([answer, ...distractors]), isEn2Ko };
  }

  function startWordLab(day) {
    if (!day.words.length) { renderEmptyStep(day, 'words', '이 Day에는 아직 단어가 없어요.'); return; }
    stopStepSession();
    const s = {
      day, step: 'words', phase: 'cards', cardIndex: 0,
      questions: [], qIndex: 0, correct: 0, wrong: [], advancing: false,
      timers: [], saved: null, saveError: '', result: null, dayStatus: null,
      correctCount: 0, totalCount: 0, score: 0,
    };
    stepSession = s;
    renderWordLab();
  }

  function beginWordQuiz(s) {
    s.questions = buildWordQuestions(s.day.words);
    s.phase = 'quiz';
    s.qIndex = 0;
    s.correct = 0;
    s.wrong = [];
    s.advancing = false;
    renderWordLab();
  }

  function renderWordLab() {
    const s = stepSession;
    if (!s) return;
    const { day } = s;
    const words = day.words;

    if (s.phase === 'summary') { renderStepSummary(s); return; }

    if (s.phase === 'cards') {
      const w = words[s.cardIndex];
      app.innerHTML = screenWrap(`
        ${stepHeader(day, 'words', `카드 ${s.cardIndex + 1}/${words.length}`)}
        <div class="progress-dots">${words.map((_, i) => `<span class="pdot ${i === s.cardIndex ? 'active' : i < s.cardIndex ? 'done' : ''}"></span>`).join('')}</div>
        <div class="word-card">
          <div class="card-kicker">🔤 단어 카드</div>
          <div class="word-en">${esc(w.en)}</div>
          <button type="button" class="speak-btn big" data-say="${esc(w.en)}">🔊 발음 듣기</button>
          <div class="word-ko">${esc(w.ko)}</div>
          ${w.example ? `
            <div class="word-example">
              <div class="example-label">예문</div>
              <div class="example-en">${esc(w.example)}</div>
              <button type="button" class="speak-btn" data-say="${esc(w.example)}">🔊 예문 듣기</button>
              ${w.example_ko ? `<div class="example-ko">${esc(w.example_ko)}</div>` : ''}
            </div>` : ''}
        </div>
        <div class="nav-row">
          <button type="button" class="btn btn-ghost" id="wc-prev" ${s.cardIndex === 0 ? 'disabled' : ''}>← 이전</button>
          ${s.cardIndex < words.length - 1
            ? '<button type="button" class="btn btn-primary" id="wc-next">다음 카드 →</button>'
            : '<button type="button" class="btn btn-success" id="wc-quiz">퀴즈 시작! 🚀</button>'}
        </div>`);
      el('#wc-prev')?.addEventListener('click', () => { s.cardIndex -= 1; renderWordLab(); });
      el('#wc-next')?.addEventListener('click', () => { s.cardIndex += 1; renderWordLab(); });
      el('#wc-quiz')?.addEventListener('click', () => beginWordQuiz(s));
      return;
    }

    // quiz
    const q = s.questions[s.qIndex];
    const total = s.questions.length;
    app.innerHTML = screenWrap(`
      ${stepHeader(day, 'words', `퀴즈 ${s.qIndex + 1}/${total}`)}
      <div class="quiz-progress">
        <div class="bar"><div class="bar-fill" style="width:${Math.round((s.qIndex / total) * 100)}%"></div></div>
      </div>
      <div class="quiz-card">
        <div class="q-kind">${q.isEn2Ko ? '영어 → 한국어' : '한국어 → 영어'}</div>
        <div class="q-prompt ${q.isEn2Ko ? 'en' : 'ko'}">${esc(q.prompt)}</div>
        ${q.isEn2Ko ? `<button type="button" class="speak-btn" data-say="${esc(q.prompt)}">🔊 발음 듣기</button>` : ''}
        <div class="q-ask">${q.isEn2Ko ? '뜻은 무엇일까요?' : '영어 단어는 무엇일까요?'}</div>
      </div>
      <div class="options" id="quiz-options">
        ${q.options.map((opt) => `<button type="button" class="option-btn" data-opt="${esc(opt)}">${esc(opt)}</button>`).join('')}
      </div>
      <div id="quiz-feedback" class="quiz-feedback"></div>`);

    app.querySelectorAll('.option-btn').forEach((btn) => {
      btn.addEventListener('click', () => handleWordAnswer(btn, q));
    });
  }

  function handleWordAnswer(btn, q) {
    const s = stepSession;
    if (!s || s.advancing) return;
    s.advancing = true;
    const chosen = btn.dataset.opt;
    const isCorrect = chosen === q.answer;
    app.querySelectorAll('.option-btn').forEach((b) => {
      b.disabled = true;
      if (b.dataset.opt === q.answer) b.classList.add('correct');
    });
    const feedback = el('#quiz-feedback');
    if (isCorrect) {
      btn.classList.add('correct');
      s.correct += 1;
      if (feedback) feedback.innerHTML = '<div class="fb-line good">정답이에요! 🎉</div>';
      later(s, () => nextWordQuestion(), 750);
    } else {
      btn.classList.add('wrong');
      s.wrong.push({
        type: 'word', item_id: q.word.id, en: q.word.en, ko: q.word.ko,
        direction: q.direction, given: chosen, prompt: q.prompt, correct: q.answer,
      });
      if (feedback) {
        feedback.innerHTML = `<div class="fb-line bad">아쉬워요! 정답은 <b>${esc(q.answer)}</b>예요. <button type="button" class="btn btn-primary btn-sm" id="quiz-next">다음 문제 →</button></div>`;
        feedback.querySelector('#quiz-next')?.addEventListener('click', () => nextWordQuestion());
      }
    }
  }

  function nextWordQuestion() {
    const s = stepSession;
    if (!s) return;
    s.advancing = false;
    s.qIndex += 1;
    if (s.qIndex >= s.questions.length) { finishWordQuiz(); return; }
    renderWordLab();
  }

  async function finishWordQuiz() {
    const s = stepSession;
    if (!s) return;
    s.phase = 'summary';
    s.correctCount = s.correct;
    s.totalCount = s.questions.length;
    s.score = s.totalCount ? Math.round((s.correctCount / s.totalCount) * 100) : 0;
    renderStepSummary(s);
    await saveStepResult(s, {
      correct_count: s.correctCount,
      total_count: s.totalCount,
      wrong_items: s.wrong,
      details: { question_count: s.totalCount },
    });
    if (stepSession === s) renderStepSummary(s);
  }

  // ---------------------------------------------------------------------------
  // Step 2 — Sentence Builder (어순 조립)
  // ---------------------------------------------------------------------------

  function startOrderLab(day) {
    if (!day.sentences.length) { renderEmptyStep(day, 'order', '이 Day에는 아직 문장이 없어요.'); return; }
    stopStepSession();
    const s = {
      day, step: 'order', sentences: day.sentences, index: 0, state: 'build',
      placed: [], pool: [], attempts: 0, firstTry: 0, wrong: [], feedback: null,
      details: [], timers: [], saved: null, saveError: '', result: null, dayStatus: null,
      correctCount: 0, totalCount: day.sentences.length, score: 0,
    };
    stepSession = s;
    loadOrderSentence();
  }

  function loadOrderSentence() {
    const s = stepSession;
    const item = s.sentences[s.index];
    s.state = 'build';
    s.attempts = 0;
    s.feedback = null;
    s.placed = [];
    const blocks = item.word_blocks.map((text, i) => ({ id: i, text }));
    s.pool = shuffleObjects(blocks, 'text');
    renderOrderLab();
  }

  function progressDots(sentences, index) {
    return `<div class="progress-dots">${sentences.map((_, i) => `<span class="pdot ${i === index ? 'active' : i < index ? 'done' : ''}"></span>`).join('')}</div>`;
  }

  function renderOrderLab() {
    const s = stepSession;
    if (!s) return;
    const { day } = s;
    const item = s.sentences[s.index];
    const hintParts = splitHint(item.structure_hint);
    const isLast = s.index === s.sentences.length - 1;

    if (s.state === 'solved') {
      app.innerHTML = screenWrap(`
        ${stepHeader(day, 'order', `문장 ${s.index + 1}/${s.sentences.length}`)}
        ${progressDots(s.sentences, s.index)}
        <div class="success-panel">
          <div class="success-title">${s.attempts === 1 ? '⭕ 정답! 첫 도전에 성공했어요 🎉' : '⭕ 정답! 고쳐서 성공했어요 👏'}</div>
          <div class="solved-sentence">${esc(item.sentence)} <button type="button" class="speak-btn" data-say="${esc(item.sentence)}">🔊</button></div>
          <div class="solved-ko">${esc(item.korean)}</div>
          ${item.grammar_point ? `<div class="tip-box">💡 ${esc(item.grammar_point)}</div>` : ''}
          <div class="nav-row">
            <button type="button" class="btn btn-success" id="builder-next">${isLast ? '결과 보기 🏁' : '다음 문장 →'}</button>
          </div>
        </div>`);
      el('#builder-next')?.addEventListener('click', () => {
        if (isLast) finishOrderLab();
        else { s.index += 1; loadOrderSentence(); }
      });
      return;
    }

    app.innerHTML = screenWrap(`
      ${stepHeader(day, 'order', `문장 ${s.index + 1}/${s.sentences.length}`)}
      ${progressDots(s.sentences, s.index)}
      <div class="builder-card">
        <div class="card-kicker">🇰🇷 한국어 뜻</div>
        <div class="ko-sentence">${esc(item.korean)}</div>
        ${hintParts.length ? `
          <div class="hint-block">
            <div class="hint-label">🧱 문장구조 힌트</div>
            <div class="hint-chips">${hintParts.map((p, i) => `<span class="hint-chip"><b>${i + 1}</b>${esc(p)}</span>`).join('<span class="hint-arrow">→</span>')}</div>
          </div>` : ''}
        <div class="answer-label">👇 영어 블록을 순서대로 눌러 문장을 완성해요</div>
        <div class="answer-area ${s.placed.length ? '' : 'empty'}" id="answer-area">
          ${s.placed.length
            ? s.placed.map((b, i) => `<button type="button" class="block placed" data-placed="${i}">${esc(b.text)}</button>`).join('')
            : '<span class="answer-empty">블록을 누르면 여기에 놓여요</span>'}
        </div>
        <div class="pool-area" id="pool-area">
          ${s.pool.map((b) => `<button type="button" class="block pool" data-pool="${b.id}">${esc(b.text)}</button>`).join('')}
        </div>
        ${s.feedback ? `<div class="fb-panel wrong">${s.feedback.html}</div>` : ''}
        <div class="nav-row">
          <button type="button" class="btn btn-ghost" id="builder-reset" ${s.placed.length ? '' : 'disabled'}>처음부터</button>
          <button type="button" class="btn btn-primary" id="builder-check" ${s.pool.length ? 'disabled' : ''}>확인하기 ✓</button>
        </div>
      </div>`);

    app.querySelectorAll('[data-pool]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = Number(btn.dataset.pool);
        const idx = s.pool.findIndex((b) => b.id === id);
        if (idx < 0) return;
        const [block] = s.pool.splice(idx, 1);
        s.placed.push(block);
        renderOrderLab();
      });
    });
    app.querySelectorAll('[data-placed]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const i = Number(btn.dataset.placed);
        const [block] = s.placed.splice(i, 1);
        if (!block) return;
        s.pool.push(block);
        renderOrderLab();
      });
    });
    el('#builder-reset')?.addEventListener('click', () => {
      const blocks = s.placed.concat(s.pool);
      s.placed = [];
      s.pool = shuffleObjects(blocks, 'text');
      s.feedback = null;
      renderOrderLab();
    });
    el('#builder-check')?.addEventListener('click', checkOrderAnswer);
  }

  function checkOrderAnswer() {
    const s = stepSession;
    if (!s) return;
    const item = s.sentences[s.index];
    const correctBlocks = item.word_blocks;
    const placedTexts = s.placed.map((b) => b.text);
    s.attempts += 1;

    const isCorrect = placedTexts.length === correctBlocks.length
      && placedTexts.every((t, i) => t === correctBlocks[i]);
    if (isCorrect) {
      if (s.attempts === 1) s.firstTry += 1;
      s.details.push({ sentence_id: item.id, first_try: s.attempts === 1, attempts: s.attempts });
      if (s.attempts > 1) {
        s.wrong.push({
          type: 'order', item_id: item.id, sentence: item.sentence,
          korean: item.korean, attempts: s.attempts,
        });
      }
      s.state = 'solved';
      s.feedback = null;
      renderOrderLab();
      return;
    }

    const hintParts = splitHint(item.structure_hint);
    const aligned = hintParts.length === correctBlocks.length;
    let idx = 0;
    while (idx < placedTexts.length && placedTexts[idx] === correctBlocks[idx]) idx += 1;
    if (idx >= correctBlocks.length) idx = correctBlocks.length - 1;
    const expected = correctBlocks[idx];
    const got = placedTexts[idx];
    const parts = [];
    if (aligned) parts.push(`<b>${idx + 1}번째 자리</b>는 <b>${esc(hintParts[idx])}</b> 자리예요.`);
    else parts.push(`<b>${idx + 1}번째 자리</b>부터 순서가 달라요.`);
    if (got !== undefined) {
      const elsewhere = correctBlocks.indexOf(got);
      if (elsewhere >= 0 && elsewhere !== idx) {
        parts.push(`‘<b>${esc(got)}</b>’는 ${elsewhere + 1}번째에 와야 해요.`);
        if (aligned) parts.push(`그 자리는 <b>${esc(hintParts[elsewhere])}</b> 자리거든요.`);
      }
    }
    parts.push(`이 자리에는 ‘<b>${esc(expected)}</b>’가 와야 해요.`);

    let html = `<div class="fb-title">🤔 아직 순서가 조금 달라요!</div><div class="fb-msg">${parts.join(' ')}</div>`;
    if (item.grammar_point) html += `<div class="fb-tip">💡 ${esc(item.grammar_point)}</div>`;
    s.feedback = { html };
    renderOrderLab();
  }

  async function finishOrderLab() {
    const s = stepSession;
    if (!s) return;
    s.correctCount = s.firstTry;
    s.totalCount = s.sentences.length;
    s.score = s.totalCount ? Math.round((s.correctCount / s.totalCount) * 100) : 0;
    renderStepSummary(s);
    await saveStepResult(s, {
      correct_count: s.correctCount,
      total_count: s.totalCount,
      wrong_items: s.wrong,
      details: { sentences: s.details },
    });
    if (stepSession === s) renderStepSummary(s);
  }

  // ---------------------------------------------------------------------------
  // Step 3 — Chunk Reading (직독직해)
  // ---------------------------------------------------------------------------

  function startChunkLab(day) {
    if (!day.sentences.length) { renderEmptyStep(day, 'chunks', '이 Day에는 아직 문장이 없어요.'); return; }
    stopStepSession();
    const s = {
      day, step: 'chunks', sentences: day.sentences, index: 0, state: 'build',
      slots: [], pool: [], attempts: 0, firstTry: 0, wrong: [], feedback: null,
      details: [], timers: [], saved: null, saveError: '', result: null, dayStatus: null,
      correctCount: 0, totalCount: day.sentences.length, score: 0,
    };
    stepSession = s;
    loadChunkSentence();
  }

  function loadChunkSentence() {
    const s = stepSession;
    const item = s.sentences[s.index];
    s.state = 'build';
    s.attempts = 0;
    s.feedback = null;
    s.slots = new Array(item.chunks.length).fill(null);
    const blocks = item.chunks.map((c, i) => ({ id: i, ko: c.ko }));
    s.pool = shuffleObjects(blocks, 'ko');
    renderChunkLab();
  }

  function renderChunkLab() {
    const s = stepSession;
    if (!s) return;
    const { day } = s;
    const item = s.sentences[s.index];
    const isLast = s.index === s.sentences.length - 1;

    if (s.state === 'solved') {
      app.innerHTML = screenWrap(`
        ${stepHeader(day, 'chunks', `문장 ${s.index + 1}/${s.sentences.length}`)}
        ${progressDots(s.sentences, s.index)}
        <div class="success-panel">
          <div class="success-title">${s.attempts === 1 ? '⭕ 정확하게 읽었어요! 첫 도전 성공 🎉' : '⭕ 정확하게 읽었어요! 고쳐서 성공 👏'}</div>
          <div class="solved-chunks">
            ${item.chunks.map((c, i) => `${i > 0 ? '<span class="slash">/</span>' : ''}<div class="solved-chunk"><b>${esc(c.en)}</b><span>${esc(c.ko)}</span></div>`).join('')}
          </div>
          <div class="solved-sentence">전체 문장: ${esc(item.sentence)} <button type="button" class="speak-btn" data-say="${esc(item.sentence)}">🔊</button></div>
          <div class="solved-ko">자연스러운 해석: ${esc(item.korean)}</div>
          <div class="nav-row">
            <button type="button" class="btn btn-success" id="chunk-next">${isLast ? '결과 보기 🏁' : '다음 문장 →'}</button>
          </div>
        </div>`);
      el('#chunk-next')?.addEventListener('click', () => {
        if (isLast) finishChunkLab();
        else { s.index += 1; loadChunkSentence(); }
      });
      return;
    }

    app.innerHTML = screenWrap(`
      ${stepHeader(day, 'chunks', `문장 ${s.index + 1}/${s.sentences.length}`)}
      ${progressDots(s.sentences, s.index)}
      <div class="chunk-card">
        <div class="card-kicker">📖 앞에서부터 끊어 읽어요</div>
        <div class="chunk-flow">
          ${item.chunks.map((c, i) => `
            <div class="chunk-unit">
              <div class="chunk-en-line">
                <button type="button" class="chunk-en" data-say="${esc(c.en)}">${esc(c.en)}</button>
                ${i < item.chunks.length - 1 ? '<span class="slash">/</span>' : ''}
              </div>
              <button type="button" class="chunk-slot ${s.slots[i] ? 'filled' : ''}" data-slot="${i}">
                ${s.slots[i] ? esc(s.slots[i].ko) : '<span class="slot-plus">뜻 놓기</span>'}
              </button>
            </div>`).join('')}
        </div>
        <div class="pool-label">👇 아래 뜻 블록을 왼쪽부터 순서대로 눌러 연결해요</div>
        <div class="pool-area" id="pool-area">
          ${s.pool.map((p) => `<button type="button" class="block pool ko" data-pool="${p.id}">${esc(p.ko)}</button>`).join('')}
        </div>
        ${s.feedback ? `<div class="fb-panel wrong">${s.feedback.html}</div>` : ''}
        <div class="nav-row">
          <button type="button" class="btn btn-ghost" id="chunk-reset" ${s.slots.some(Boolean) ? '' : 'disabled'}>처음부터</button>
          <button type="button" class="btn btn-primary" id="chunk-check" ${s.pool.length ? 'disabled' : ''}>확인하기 ✓</button>
        </div>
      </div>`);

    app.querySelectorAll('[data-pool]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = Number(btn.dataset.pool);
        const idx = s.pool.findIndex((p) => p.id === id);
        if (idx < 0) return;
        const emptySlot = s.slots.findIndex((sl) => sl === null);
        if (emptySlot < 0) return;
        const [block] = s.pool.splice(idx, 1);
        s.slots[emptySlot] = block;
        renderChunkLab();
      });
    });
    app.querySelectorAll('[data-slot]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const i = Number(btn.dataset.slot);
        const block = s.slots[i];
        if (!block) return;
        s.slots[i] = null;
        s.pool.push(block);
        renderChunkLab();
      });
    });
    el('#chunk-reset')?.addEventListener('click', () => {
      const blocks = s.slots.filter(Boolean).concat(s.pool);
      s.slots = new Array(item.chunks.length).fill(null);
      s.pool = shuffleObjects(blocks, 'ko');
      s.feedback = null;
      renderChunkLab();
    });
    el('#chunk-check')?.addEventListener('click', checkChunkAnswer);
  }

  function checkChunkAnswer() {
    const s = stepSession;
    if (!s) return;
    const item = s.sentences[s.index];
    s.attempts += 1;
    const isCorrect = item.chunks.every((c, i) => s.slots[i] && s.slots[i].ko === c.ko);
    if (isCorrect) {
      if (s.attempts === 1) s.firstTry += 1;
      s.details.push({ sentence_id: item.id, first_try: s.attempts === 1, attempts: s.attempts });
      if (s.attempts > 1) {
        s.wrong.push({
          type: 'chunks', item_id: item.id, sentence: item.sentence,
          korean: item.korean, attempts: s.attempts,
        });
      }
      s.state = 'solved';
      s.feedback = null;
      renderChunkLab();
      return;
    }

    let idx = 0;
    while (idx < item.chunks.length && s.slots[idx] && s.slots[idx].ko === item.chunks[idx].ko) idx += 1;
    if (idx >= item.chunks.length) idx = item.chunks.length - 1;
    const expectedKo = item.chunks[idx].ko;
    const got = s.slots[idx] ? s.slots[idx].ko : null;
    const parts = [`<b>${idx + 1}번째</b> ‘<b>${esc(item.chunks[idx].en)}</b>’는 ‘<b>${esc(expectedKo)}</b>’라는 뜻이에요.`];
    if (got && got !== expectedKo) {
      parts.push(`지금은 ‘<b>${esc(got)}</b>’가 붙어 있네요.`);
      const elsewhere = item.chunks.findIndex((c) => c.ko === got);
      if (elsewhere >= 0 && elsewhere !== idx) {
        parts.push(`‘${esc(got)}’는 ${elsewhere + 1}번째 ‘<b>${esc(item.chunks[elsewhere].en)}</b>’에 붙여야 해요.`);
      }
    }
    s.feedback = { html: `<div class="fb-title">🤔 뜻이 조금 어긋났어요!</div><div class="fb-msg">${parts.join(' ')}</div>` };
    renderChunkLab();
  }

  async function finishChunkLab() {
    const s = stepSession;
    if (!s) return;
    s.correctCount = s.firstTry;
    s.totalCount = s.sentences.length;
    s.score = s.totalCount ? Math.round((s.correctCount / s.totalCount) * 100) : 0;
    renderStepSummary(s);
    await saveStepResult(s, {
      correct_count: s.correctCount,
      total_count: s.totalCount,
      wrong_items: s.wrong,
      details: { sentences: s.details },
    });
    if (stepSession === s) renderStepSummary(s);
  }

  // ---------------------------------------------------------------------------
  // Dad — login (PIN keypad)
  // ---------------------------------------------------------------------------

  function renderDadLogin(seq) {
    document.body.classList.add('dad-mode');
    let pin = '';
    let busy = false;

    app.innerHTML = screenWrap(`
      <header class="topbar">
        <button type="button" class="icon-btn" data-go="#/" aria-label="홈으로">←</button>
        <div class="topbar-title">👨 아빠 대시보드</div>
        <div class="topbar-right"></div>
      </header>
      <div class="pin-card" id="pin-card">
        <div class="pin-icon">🔒</div>
        <h2>아빠 확인</h2>
        <p class="muted">대시보드에 들어가려면 4자리 PIN을 입력해 주세요.</p>
        <div class="pin-dots" id="pin-dots"><span></span><span></span><span></span><span></span></div>
        <div class="pin-error" id="pin-error"></div>
        <div class="keypad" id="keypad">
          ${['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((n) => `<button type="button" class="key" data-key="${n}">${n}</button>`).join('')}
          <button type="button" class="key key-ghost" data-key="clear">C</button>
          <button type="button" class="key" data-key="0">0</button>
          <button type="button" class="key key-ghost" data-key="back">⌫</button>
        </div>
      </div>`, 'dad dad-login');

    const paint = () => {
      app.querySelectorAll('#pin-dots span').forEach((d, i) => d.classList.toggle('filled', i < pin.length));
    };
    const showError = (msg) => {
      const node = el('#pin-error');
      if (node) node.textContent = msg || '';
    };

    async function submitPin() {
      if (busy) return;
      busy = true;
      try {
        const res = await api('/api/dad/login', { method: 'POST', body: { pin } });
        setDadToken(res.token);
        toast('어서 오세요, 아빠! 👋');
        pin = '';
        navigate('#/dad/progress');
      } catch (err) {
        showError(err.message || 'PIN이 맞지 않아요.');
        const card = el('#pin-card');
        if (card) {
          card.classList.remove('shake');
          void card.offsetWidth;
          card.classList.add('shake');
        }
        pin = '';
        paint();
      } finally {
        busy = false;
      }
    }

    function handleKey(key) {
      if (!document.getElementById('pin-dots')) return;
      if (key === 'clear') { pin = ''; showError(''); paint(); return; }
      if (key === 'back') { pin = pin.slice(0, -1); paint(); return; }
      if (!/^\d$/.test(key)) return;
      if (pin.length >= 4) return;
      pin += key;
      showError('');
      paint();
      if (pin.length === 4) submitPin();
    }

    app.querySelectorAll('.key').forEach((btn) => {
      btn.addEventListener('click', () => handleKey(btn.dataset.key));
    });

    loginKeyHandler = (e) => {
      if (!document.getElementById('pin-dots')) { cleanupLoginKeyHandler(); return; }
      if (e.key >= '0' && e.key <= '9' && e.key.length === 1) handleKey(e.key);
      else if (e.key === 'Backspace') handleKey('back');
      else if (e.key === 'Escape') handleKey('clear');
    };
    window.addEventListener('keydown', loginKeyHandler);
  }

  // ---------------------------------------------------------------------------
  // Dad — dashboard shell
  // ---------------------------------------------------------------------------

  async function renderDadHome(tab, seq) {
    document.body.classList.add('dad-mode');
    if (!state.dadToken) { cleanupLoginKeyHandler(); renderDadLogin(seq); return; }

    let overview;
    try {
      overview = await api('/api/dad/overview', { dad: true });
    } catch (err) {
      if (err.status === 401) {
        setDadToken('');
        cleanupLoginKeyHandler();
        renderDadLogin(seq);
        toast('PIN을 다시 입력해 주세요.');
        return;
      }
      throw err;
    }
    if (seq !== navSeq) return;
    state.dadOverview = overview;

    const tabs = [
      ['progress', '📊 진도'],
      ['test', '📝 1:1 테스트'],
      ['manage', '➕ 학습 세트'],
      ['settings', '⚙️ 설정'],
    ];
    if (!tabs.some(([key]) => key === tab)) { navigate('#/dad/progress'); return; }

    app.innerHTML = screenWrap(`
      <header class="topbar">
        <button type="button" class="icon-btn" data-go="#/" aria-label="홈으로">←</button>
        <div class="topbar-title">👨 아빠 대시보드</div>
        <button type="button" class="btn btn-ghost btn-sm" id="dad-refresh">새로고침 ↻</button>
      </header>
      <nav class="dad-tabs" id="dad-tabs">
        ${tabs.map(([key, label]) => `<button type="button" class="dad-tab ${tab === key ? 'active' : ''}" data-tab="${key}">${label}</button>`).join('')}
      </nav>
      <div id="dad-content"></div>`, 'dad');

    app.querySelectorAll('.dad-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (btn.dataset.tab === 'test' && currentParts()[1] === 'test') {
          state.activeTest = null;
          state.testIndex = null;
          route();
          return;
        }
        state.activeTest = null;
        state.testIndex = null;
        if (btn.dataset.tab !== 'test') state.testScope = null;
        navigate(`#/dad/${btn.dataset.tab}`);
      });
    });
    el('#dad-refresh')?.addEventListener('click', () => {
      state.activeTest = null;
      state.testIndex = null;
      route();
    });

    const content = el('#dad-content');
    if (!content) return;
    if (tab === 'progress') {
      content.innerHTML = dadProgressHtml(overview);
    } else if (tab === 'test') {
      content.innerHTML = dadTestHtml(overview);
      bindDadTestTab(content, overview);
    } else if (tab === 'manage') {
      content.innerHTML = dadManageHtml(overview);
      bindDadManageTab(content, overview);
    } else if (tab === 'settings') {
      content.innerHTML = dadSettingsHtml(overview);
      bindDadSettingsTab(content, overview);
    }
  }

  async function refreshDadView() {
    await route();
  }

  // ---------------------------------------------------------------------------
  // Dad — progress tab
  // ---------------------------------------------------------------------------

  function wrongNoteHtml(w, step) {
    const meta = STEP_META[step];
    if (w.type === 'word' || step === 'words') {
      const en = w.en || (w.prompt && /[A-Za-z]/.test(w.prompt) ? w.prompt : '');
      const ko = w.ko || '';
      const given = w.given && w.given !== w.correct ? w.given : '';
      return `<div class="wn-item">
        <span class="wn-tag ${meta.color}">${meta.icon} 단어</span>
        <span class="wn-main"><b>${esc(en)}</b>${ko ? ` — ${esc(ko)}` : ''}${!ko && w.correct ? ` — ${esc(w.correct)}` : ''}</span>
        ${given ? `<span class="wn-given">아들 답: ${esc(given)}</span>` : ''}
        ${en ? `<button type="button" class="speak-btn small" data-say="${esc(en)}">🔊</button>` : ''}
      </div>`;
    }
    const sentence = w.sentence || w.correct || '';
    const kind = step === 'order' ? '어순' : '직독';
    return `<div class="wn-item">
      <span class="wn-tag ${meta.color}">${meta.icon} ${kind}</span>
      <span class="wn-main"><b>${esc(sentence)}</b>${w.korean ? ` — ${esc(w.korean)}` : ''}${w.attempts ? ` <small class="muted">(${w.attempts}번 만에 성공)</small>` : ''}</span>
      ${sentence && /[A-Za-z]/.test(sentence) ? `<button type="button" class="speak-btn small" data-say="${esc(sentence)}">🔊</button>` : ''}
    </div>`;
  }

  function dadProgressHtml(overview) {
    const s = overview.summary;
    const days = overview.days;
    const statCards = `
      <div class="stat-grid">
        <div class="stat-card"><span class="sc-ico">✅</span><b>${s.completed_days}<small> / ${s.total_days}</small></b><span>완료한 Day</span></div>
        <div class="stat-card"><span class="sc-ico">🎯</span><b>${s.average_score == null ? '—' : `${s.average_score}<small>점</small>`}</b><span>평균 점수</span></div>
        <div class="stat-card"><span class="sc-ico">🕒</span><b class="small-num">${s.last_studied ? fmtDate(s.last_studied) : '—'}</b><span>최근 학습</span></div>
      </div>`;

    if (!days.length) {
      return `${statCards}<div class="empty-box big">학습 세트가 없어요. ‘➕ 학습 세트’ 탭에서 새 Day를 만들어 보세요.</div>`;
    }

    const dayCards = days.map((d) => {
      const st = STATUS_META[d.status] || STATUS_META.not_started;
      const scoreCells = STEP_ORDER.map((step) => {
        const meta = STEP_META[step];
        const r = d.steps[step];
        if (!r) {
          return `<div class="score-cell empty">
            <div class="sc-label">${meta.icon} ${meta.name}</div>
            <div class="sc-score none">—</div>
            <div class="sc-meta">아직 안 했어요</div>
          </div>`;
        }
        const wrongCount = (r.wrong_items || []).length;
        return `<div class="score-cell">
          <div class="sc-label">${meta.icon} ${meta.name}</div>
          <div class="sc-score">${r.score}<small>점</small></div>
          <div class="sc-bar"><span style="width:${Math.max(0, Math.min(100, r.score))}%"></span></div>
          <div class="sc-meta">${r.correct_count}/${r.total_count} · ${fmtDate(r.completed_at)}${r.attempts > 1 ? ` · ${r.attempts}회 시도` : ''}${wrongCount ? ` · 오답 ${wrongCount}` : ''}</div>
        </div>`;
      }).join('');

      const notesList = [];
      STEP_ORDER.forEach((step) => {
        const r = d.steps[step];
        if (!r) return;
        (r.wrong_items || []).forEach((w) => notesList.push(wrongNoteHtml(w, step)));
      });
      const hasAnyStep = STEP_ORDER.some((step) => d.steps[step]);
      const notesHtml = notesList.length
        ? `<div class="wn-list">${notesList.join('')}</div>`
        : (hasAnyStep
          ? '<div class="wn-empty">틀린 문제가 없어요 👍</div>'
          : '<div class="wn-empty none">아직 학습 기록이 없어요</div>');

      return `
        <section class="dash-day">
          <div class="dash-day-head">
            <span class="dash-day-emoji">${esc(d.emoji)}</span>
            <div class="dash-day-title-wrap">
              <div class="dash-day-title">Day ${d.day_number} · ${esc(d.title)} <span class="badge ${st.cls}">${st.label}</span></div>
              <div class="dash-day-sub">${esc(d.subtitle)} · 단어 ${d.word_count}개 · 문장 ${d.sentence_count}개${d.last_studied ? ` · 최근 학습 ${fmtDate(d.last_studied)}` : ''}</div>
            </div>
          </div>
          <div class="score-grid">${scoreCells}</div>
          <div class="wrong-notes">
            <div class="wn-title">📝 오답 노트${notesList.length ? ` (${notesList.length})` : ''}</div>
            ${notesHtml}
          </div>
        </section>`;
    }).join('');
    return `${statCards}<div class="day-dash-list">${dayCards}</div>`;
  }

  // ---------------------------------------------------------------------------
  // Dad — 1:1 test tab
  // ---------------------------------------------------------------------------

  function dadTestHtml(overview) {
    const days = overview.days;
    const tests = overview.tests;
    const scope = state.testScope || null;

    const scopeList = days.map((d) => {
      const st = STATUS_META[d.status] || STATUS_META.not_started;
      const total = d.word_count + d.sentence_count;
      return `<button type="button" class="scope-card ${scope === `day:${d.id}` ? 'selected' : ''}" data-scope="day:${d.id}">
        <span class="scope-emoji">${esc(d.emoji)}</span>
        <span class="scope-info">
          <b>Day ${d.day_number} · ${esc(d.title)}</b>
          <small>단어 ${d.word_count}개 · 문장 ${d.sentence_count}개 (${total}문제)</small>
        </span>
        <span class="badge ${st.cls}">${st.label}</span>
      </button>`;
    }).join('');

    let optionsHtml = '';
    if (scope === 'all') {
      optionsHtml = `
        <div class="test-options">
          <div class="opt-row">
            <label for="test-count">문항 수</label>
            <input type="number" id="test-count" min="1" max="100" value="${esc(state.testCount || '10')}">
          </div>
          <label class="opt-check"><input type="checkbox" id="test-shuffle" ${state.testShuffle !== false ? 'checked' : ''}> 문제 순서 섞기</label>
          <button type="button" class="btn btn-primary btn-block" id="start-test">🎲 전체에서 테스트 시작</button>
        </div>`;
    } else if (scope && scope.startsWith('day:')) {
      const d = days.find((x) => `day:${x.id}` === scope);
      if (d) {
        optionsHtml = `
          <div class="test-options">
            <div class="opt-row">
              <label for="test-count">문항 수 <small>(비우면 전체 ${d.word_count + d.sentence_count}문제)</small></label>
              <input type="number" id="test-count" min="1" max="100" placeholder="전체" value="${esc(state.testCount || '')}">
            </div>
            <label class="opt-check"><input type="checkbox" id="test-shuffle" ${state.testShuffle !== false ? 'checked' : ''}> 문제 순서 섞기</label>
            <button type="button" class="btn btn-primary btn-block" id="start-test">▶ Day ${d.day_number} 테스트 시작</button>
          </div>`;
      }
    }

    const historyHtml = tests.length ? tests.map((t) => `
      <div class="test-history ${t.status}">
        <div class="th-main">
          <div class="th-title"><b>${esc(t.scope_label)}</b> <span class="badge ${t.status === 'completed' ? 'badge-green' : 'badge-yellow'}">${t.status === 'completed' ? '완료' : '진행중'}</span></div>
          <div class="th-meta">${fmtDate(t.completed_at || t.created_at)} · ⭕ ${t.pass_count} · ❌ ${t.retry_count}${t.ungraded_count ? ` · 남은 문제 ${t.ungraded_count}` : ''}</div>
          ${t.dad_note ? `<div class="th-note">💬 ${esc(t.dad_note)}</div>` : ''}
        </div>
        <div class="th-actions">
          <button type="button" class="btn ${t.status === 'in_progress' ? 'btn-primary' : 'btn-ghost'} btn-sm" data-open-test="${t.id}">${t.status === 'in_progress' ? '이어서 하기 ▶' : '보기'}</button>
          <button type="button" class="btn btn-ghost btn-sm danger" data-delete-test="${t.id}">삭제</button>
        </div>
      </div>`).join('') : '<div class="empty-box">아직 테스트 기록이 없어요. 위에서 첫 테스트를 만들어 보세요!</div>';

    return `
      <div class="dad-tab-body test-tab">
        <section class="dash-card">
          <h3>📝 아들에게 1:1 테스트</h3>
          <p class="muted">문제를 하나씩 보며 아들의 대답을 듣고 <b>⭕ 통과</b> / <b>❌ 다시 연습</b>을 눌러 주세요. 결과와 한마디는 Eddy 화면에 보여요.</p>
          <div class="scope-list">${scopeList}
            <button type="button" class="scope-card scope-all ${scope === 'all' ? 'selected' : ''}" data-scope="all">
              <span class="scope-emoji">🎲</span>
              <span class="scope-info"><b>전체 복습 (랜덤)</b><small>모든 Day에서 골고루 뽑아요</small></span>
              <span class="badge badge-blue">전체</span>
            </button>
          </div>
          ${optionsHtml}
        </section>
        <section class="dash-card">
          <h3>🗂 지난 테스트</h3>
          ${historyHtml}
        </section>
      </div>`;
  }

  function bindDadTestTab(content, overview) {
    content.querySelectorAll('[data-scope]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.testScope = btn.dataset.scope;
        state.testCount = '';
        content.innerHTML = dadTestHtml(overview);
        bindDadTestTab(content, overview);
      });
    });
    const countInput = content.querySelector('#test-count');
    if (countInput) countInput.addEventListener('input', () => { state.testCount = countInput.value; });
    const shuffleInput = content.querySelector('#test-shuffle');
    if (shuffleInput) shuffleInput.addEventListener('change', () => { state.testShuffle = shuffleInput.checked; });

    content.querySelector('#start-test')?.addEventListener('click', () => {
      startDadTest(state.testScope, state.testCount, state.testShuffle !== false);
    });

    content.querySelectorAll('[data-open-test]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          const res = await api(`/api/dad/tests/${btn.dataset.openTest}`, { dad: true });
          state.activeTest = res.test;
          state.testIndex = null;
          openTestRunner(content);
        } catch (err) { toast(err.message || '테스트를 불러오지 못했어요'); }
      });
    });

    content.querySelectorAll('[data-delete-test]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        if (!window.confirm('이 테스트 기록을 삭제할까요? Eddy 화면의 한마디도 사라져요.')) return;
        try {
          await api(`/api/dad/tests/${btn.dataset.deleteTest}`, { method: 'DELETE', dad: true });
          toast('삭제했어요');
          await refreshDadView();
        } catch (err) { toast(err.message || '삭제하지 못했어요'); }
      });
    });
  }

  async function startDadTest(scope, countRaw, shuffle) {
    if (!scope) { toast('먼저 테스트할 Day를 골라 주세요'); return; }
    const body = { day_id: scope === 'all' ? null : Number(scope.replace('day:', '')), shuffle: !!shuffle };
    if (countRaw !== '' && countRaw != null) {
      const n = Number(countRaw);
      if (!Number.isInteger(n) || n < 1 || n > 100) { toast('문항 수는 1~100 사이로 정해 주세요'); return; }
      body.count = n;
    }
    try {
      const res = await api('/api/dad/tests', { method: 'POST', body, dad: true });
      state.activeTest = res.test;
      state.testIndex = null;
      const content = el('#dad-content');
      if (content) openTestRunner(content);
    } catch (err) { toast(err.message || '테스트를 만들지 못했어요'); }
  }

  function testCounts(test) {
    const counts = { total: test.items.length, pass: 0, retry: 0, ungraded: 0 };
    test.items.forEach((it) => {
      if (it.result === 'pass') counts.pass += 1;
      else if (it.result === 'retry') counts.retry += 1;
      else counts.ungraded += 1;
    });
    return counts;
  }

  function openTestRunner(content) {
    const test = state.activeTest;
    if (!test) return;
    if (test.status !== 'in_progress') { renderTestSummaryView(content); return; }
    const counts = testCounts(test);
    if (counts.ungraded === 0) { renderTestSummaryView(content); return; }
    let idx = state.testIndex;
    if (idx == null || idx < 0 || idx >= test.items.length || test.items[idx].result) {
      idx = test.items.findIndex((it) => !it.result);
      if (idx < 0) idx = 0;
    }
    state.testIndex = idx;
    renderTestRunnerView(content);
  }

  function renderTestRunnerView(content) {
    const test = state.activeTest;
    if (!test) return;
    const idx = state.testIndex;
    const item = test.items[idx];
    const counts = testCounts(test);
    const graded = counts.pass + counts.retry;
    const promptHasEn = /[A-Za-z]/.test(item.prompt);
    const answerHasEn = /[A-Za-z]/.test(item.answer);
    const detail = item.detail || {};

    content.innerHTML = `
      <div class="test-runner">
        <div class="runner-head">
          <button type="button" class="btn btn-ghost btn-sm" id="runner-back">← 테스트 목록</button>
          <div class="runner-title">${esc(test.scope_label)}</div>
          <div class="runner-count">${graded} / ${counts.total} 채점</div>
        </div>
        <div class="bar"><div class="bar-fill" style="width:${counts.total ? Math.round((graded / counts.total) * 100) : 0}%"></div></div>
        <div class="test-dots">
          ${test.items.map((it, i) => `<button type="button" class="tdot ${it.result === 'pass' ? 'pass' : it.result === 'retry' ? 'retry' : ''} ${i === idx ? 'current' : ''}" data-jump="${i}">${i + 1}</button>`).join('')}
        </div>
        <div class="test-card">
          <div class="tc-tag ${item.item_type}">${item.item_type === 'word' ? '🔤 단어' : '🧩 문장'}</div>
          <div class="tc-prompt">${esc(item.prompt)}${promptHasEn ? ` <button type="button" class="speak-btn" data-say="${esc(item.prompt)}">🔊</button>` : ''}</div>
          <div class="tc-sub">${esc(item.prompt_sub)}</div>
          <button type="button" class="btn btn-ghost" id="show-answer">정답 보기 👀</button>
          <div class="tc-answer hidden" id="answer-box">
            <div class="ans-label">정답</div>
            <div class="ans-main">${esc(item.answer)}${answerHasEn ? ` <button type="button" class="speak-btn" data-say="${esc(item.answer)}">🔊</button>` : ''}</div>
            ${item.answer_sub ? `<div class="ans-sub">${item.item_type === 'word' ? `예문: ${esc(item.answer_sub)}` : `구조: ${esc(item.answer_sub)}`}</div>` : ''}
            ${item.item_type === 'sentence' && Array.isArray(detail.chunks) && detail.chunks.length
              ? `<div class="ans-chunks">${detail.chunks.map((c) => `<span class="ans-chunk"><b>${esc(c.en)}</b><small>${esc(c.ko)}</small></span>`).join('<span class="slash">/</span>')}</div>`
              : ''}
            ${item.item_type === 'sentence' && detail.grammar_point ? `<div class="ans-tip">💡 ${esc(detail.grammar_point)}</div>` : ''}
            ${item.item_type === 'word' && detail.example_ko ? `<div class="ans-sub">${esc(detail.example_ko)}</div>` : ''}
          </div>
          <div class="grade-row">
            <button type="button" class="btn-grade pass ${item.result === 'pass' ? 'selected' : ''}" data-grade="pass">⭕ 통과</button>
            <button type="button" class="btn-grade retry ${item.result === 'retry' ? 'selected' : ''}" data-grade="retry">❌ 다시 연습</button>
          </div>
        </div>
        <div class="runner-foot">
          <button type="button" class="btn btn-ghost btn-sm" id="runner-prev" ${idx === 0 ? 'disabled' : ''}>← 이전 문제</button>
          <button type="button" class="btn btn-ghost btn-sm" id="runner-next" ${idx === test.items.length - 1 ? 'disabled' : ''}>다음 문제 →</button>
          <button type="button" class="btn btn-ghost btn-sm" id="runner-summary">결과 보기 🏁</button>
        </div>
      </div>`;

    content.querySelector('#runner-back')?.addEventListener('click', () => {
      state.activeTest = null;
      state.testIndex = null;
      navigate('#/dad/test');
    });
    content.querySelectorAll('[data-jump]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.testIndex = Number(btn.dataset.jump);
        renderTestRunnerView(content);
      });
    });
    content.querySelector('#show-answer')?.addEventListener('click', (e) => {
      const box = content.querySelector('#answer-box');
      if (!box) return;
      box.classList.toggle('hidden');
      e.currentTarget.textContent = box.classList.contains('hidden') ? '정답 보기 👀' : '정답 숨기기 🙈';
    });
    content.querySelectorAll('[data-grade]').forEach((btn) => {
      btn.addEventListener('click', () => gradeTestItem(content, btn.dataset.grade));
    });
    content.querySelector('#runner-prev')?.addEventListener('click', () => {
      state.testIndex = Math.max(0, idx - 1);
      renderTestRunnerView(content);
    });
    content.querySelector('#runner-next')?.addEventListener('click', () => {
      state.testIndex = Math.min(test.items.length - 1, idx + 1);
      renderTestRunnerView(content);
    });
    content.querySelector('#runner-summary')?.addEventListener('click', () => {
      renderTestSummaryView(content);
    });
  }

  async function gradeTestItem(content, result) {
    const test = state.activeTest;
    if (!test) return;
    if (test.status !== 'in_progress') { toast('이미 마친 테스트예요'); return; }
    if (gradingBusy) return;
    gradingBusy = true;
    const item = test.items[state.testIndex];
    try {
      const res = await api(`/api/dad/tests/${test.id}/items/${item.id}`, {
        method: 'PATCH', body: { result }, dad: true,
      });
      state.activeTest = res.test;
      const items = res.test.items;
      let next = items.findIndex((it, j) => !it.result && j > state.testIndex);
      if (next < 0) next = items.findIndex((it) => !it.result);
      if (next >= 0) {
        state.testIndex = next;
        renderTestRunnerView(content);
      } else {
        renderTestSummaryView(content);
      }
    } catch (err) {
      toast(err.message || '채점을 저장하지 못했어요');
    } finally {
      gradingBusy = false;
    }
  }

  function renderTestSummaryView(content) {
    const test = state.activeTest;
    if (!test) return;
    const counts = testCounts(test);
    const readOnly = test.status !== 'in_progress';

    content.innerHTML = `
      <div class="test-summary">
        <div class="ts-head">
          <button type="button" class="btn btn-ghost btn-sm" id="summary-back">← 테스트 목록</button>
          <h3>🏁 ${esc(test.scope_label)}</h3>
          <span class="badge ${readOnly ? 'badge-green' : 'badge-yellow'}">${readOnly ? '마친 테스트' : '채점 중'}</span>
        </div>
        <div class="ts-counts">
          <div class="ts-cell pass"><b>${counts.pass}</b><span>⭕ 통과</span></div>
          <div class="ts-cell retry"><b>${counts.retry}</b><span>❌ 다시 연습</span></div>
          <div class="ts-cell gray"><b>${counts.ungraded}</b><span>미채점</span></div>
        </div>
        <div class="ts-items">
          ${test.items.map((it, i) => `
            <div class="ts-item ${it.result || 'none'}">
              <span class="ts-mark">${it.result === 'pass' ? '⭕' : it.result === 'retry' ? '❌' : '⬜'}</span>
              <div class="ts-q">
                <div class="ts-prompt">${esc(it.prompt)} <small>${esc(it.prompt_sub)}</small></div>
                <div class="ts-answer">→ ${esc(it.answer)}</div>
              </div>
              ${readOnly ? '' : `<button type="button" class="btn btn-ghost btn-sm" data-regrade="${i}">${it.result ? '바꾸기' : '채점하기'}</button>`}
            </div>`).join('')}
        </div>
        ${!readOnly && counts.ungraded ? `<button type="button" class="btn btn-ghost btn-block" id="summary-resume">남은 문제 계속 채점하기 (${counts.ungraded}문제)</button>` : ''}
        ${readOnly ? `
          ${test.dad_note ? `<div class="ts-note">💬 ${esc(test.dad_note)}</div>` : ''}
          <div class="ts-done-line">${fmtDate(test.completed_at)}에 마친 테스트예요.</div>
          <button type="button" class="btn btn-ghost danger" id="summary-delete">이 테스트 기록 삭제</button>
        ` : `
          <div class="note-box">
            <label for="dad-note">💬 아빠 한마디 <small>(Eddy 화면에도 보여요)</small></label>
            <textarea id="dad-note" maxlength="500" rows="3" placeholder="예: 발음이 좋아졌어! after school은 한 덩어리로 말해 보자!">${esc(test.dad_note || '')}</textarea>
            <button type="button" class="btn btn-primary btn-block" id="finish-test">결과 저장하고 마치기 ✅</button>
          </div>`}
      </div>`;

    content.querySelector('#summary-back')?.addEventListener('click', () => {
      state.activeTest = null;
      state.testIndex = null;
      navigate('#/dad/test');
    });
    content.querySelectorAll('[data-regrade]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (test.status !== 'in_progress') return;
        state.testIndex = Number(btn.dataset.regrade);
        renderTestRunnerView(content);
      });
    });
    content.querySelector('#summary-resume')?.addEventListener('click', () => {
      const j = test.items.findIndex((it) => !it.result);
      state.testIndex = j >= 0 ? j : 0;
      renderTestRunnerView(content);
    });
    content.querySelector('#finish-test')?.addEventListener('click', async () => {
      const note = (content.querySelector('#dad-note')?.value || '').trim();
      try {
        await api(`/api/dad/tests/${test.id}/finish`, { method: 'POST', body: { dad_note: note }, dad: true });
        toast('저장했어요! Eddy 화면에 한마디가 보여요 💬');
        state.activeTest = null;
        state.testIndex = null;
        navigate('#/dad/test');
      } catch (err) { toast(err.message || '저장하지 못했어요'); }
    });
    content.querySelector('#summary-delete')?.addEventListener('click', async () => {
      if (!window.confirm('이 테스트 기록을 삭제할까요? Eddy 화면의 한마디도 사라져요.')) return;
      try {
        await api(`/api/dad/tests/${test.id}`, { method: 'DELETE', dad: true });
        toast('삭제했어요');
        state.activeTest = null;
        state.testIndex = null;
        navigate('#/dad/test');
      } catch (err) { toast(err.message || '삭제하지 못했어요'); }
    });
  }

  // ---------------------------------------------------------------------------
  // Dad — curriculum management tab
  // ---------------------------------------------------------------------------

  function dadManageHtml(overview) {
    const days = overview.days;
    const dayCards = days.length ? days.map((d) => `
      <section class="edit-day">
        <div class="edit-day-head">
          <span class="edit-day-emoji">${esc(d.emoji)}</span>
          <div class="edit-day-info">
            <div class="edit-day-title"><b>Day ${d.day_number} · ${esc(d.title)}</b> <span class="muted">${esc(d.subtitle)}</span></div>
            <div class="edit-day-desc">${esc(d.description)}<br><small class="muted">단어 ${d.words.length}개 · 문장 ${d.sentences.length}개</small></div>
          </div>
          <div class="edit-day-actions">
            <button type="button" class="btn btn-ghost btn-sm" data-edit-day="${d.id}">✏️ Day 정보</button>
            <button type="button" class="btn btn-primary btn-sm" data-add-word="${d.id}">+ 단어</button>
            <button type="button" class="btn btn-primary btn-sm" data-add-sentence="${d.id}">+ 문장</button>
            <button type="button" class="btn btn-ghost btn-sm danger" data-del-day="${d.id}">🗑️ Day 삭제</button>
          </div>
        </div>
        <div class="edit-lists">
          <div class="edit-list">
            <div class="el-title">🔤 단어 (${d.words.length})</div>
            ${d.words.length ? d.words.map((w) => `
              <div class="edit-row">
                <div class="er-main"><b>${esc(w.en)}</b> <span class="er-ko">${esc(w.ko)}</span>${w.example ? `<small>${esc(w.example)}${w.example_ko ? ` · ${esc(w.example_ko)}` : ''}</small>` : ''}</div>
                <button type="button" class="icon-btn sm" data-edit-word="${w.id}" aria-label="단어 수정">✏️</button>
                <button type="button" class="icon-btn sm" data-del-word="${w.id}" aria-label="단어 삭제">🗑️</button>
              </div>`).join('') : '<div class="el-empty">단어가 없어요.</div>'}
          </div>
          <div class="edit-list">
            <div class="el-title">🧩 문장 (${d.sentences.length})</div>
            ${d.sentences.length ? d.sentences.map((s) => `
              <div class="edit-row">
                <div class="er-main"><b>${esc(s.sentence)}</b><small>${esc(s.korean)}</small><small class="muted">청크 ${s.chunks.length}개 · 블록 ${s.word_blocks.length}개</small></div>
                <button type="button" class="icon-btn sm" data-edit-sentence="${s.id}" aria-label="문장 수정">✏️</button>
                <button type="button" class="icon-btn sm" data-del-sentence="${s.id}" aria-label="문장 삭제">🗑️</button>
              </div>`).join('') : '<div class="el-empty">문장이 없어요.</div>'}
          </div>
        </div>
      </section>`).join('') : '<div class="empty-box big">아직 Day가 없어요. ‘＋ 새 Day 만들기’로 첫 Day를 만들어 보세요.</div>';

    return `
      <div class="dad-tab-body manage-tab">
        <div class="manage-head">
          <div>
            <h3>➕ 학습 세트 관리</h3>
            <p class="muted">원어민 수업에서 배운 단어와 문장을 직접 추가하거나 새 Day를 만들 수 있어요.</p>
          </div>
          <button type="button" class="btn btn-primary" id="add-day">＋ 새 Day 만들기</button>
        </div>
        ${dayCards}
      </div>`;
  }

  function findWord(overview, id) {
    for (const d of overview.days) {
      const w = d.words.find((x) => x.id === id);
      if (w) return w;
    }
    return null;
  }

  function findSentence(overview, id) {
    for (const d of overview.days) {
      const s = d.sentences.find((x) => x.id === id);
      if (s) return s;
    }
    return null;
  }

  function bindDadManageTab(content, overview) {
    content.querySelector('#add-day')?.addEventListener('click', () => openDayModal(null));
    content.querySelectorAll('[data-edit-day]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const day = overview.days.find((d) => d.id === Number(btn.dataset.editDay));
        if (day) openDayModal(day);
      });
    });
    content.querySelectorAll('[data-del-day]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const day = overview.days.find((d) => d.id === Number(btn.dataset.delDay));
        if (!day) return;
        if (!window.confirm(`Day ${day.day_number} · ${day.title}을(를) 삭제할까요?\n이 Day의 단어·문장·진도·오답 기록이 모두 지워져요.`)) return;
        try {
          await api(`/api/dad/days/${day.id}`, { method: 'DELETE', dad: true });
          toast('Day를 삭제했어요');
          await refreshDadView();
        } catch (err) { toast(err.message || '삭제하지 못했어요'); }
      });
    });
    content.querySelectorAll('[data-add-word]').forEach((btn) => {
      btn.addEventListener('click', () => openWordModal(Number(btn.dataset.addWord), null));
    });
    content.querySelectorAll('[data-edit-word]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const word = findWord(overview, Number(btn.dataset.editWord));
        if (word) openWordModal(word.day_id, word);
      });
    });
    content.querySelectorAll('[data-del-word]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const word = findWord(overview, Number(btn.dataset.delWord));
        if (!word) return;
        if (!window.confirm(`‘${word.en}’ 단어를 삭제할까요?`)) return;
        try {
          await api(`/api/dad/words/${word.id}`, { method: 'DELETE', dad: true });
          toast('단어를 삭제했어요');
          await refreshDadView();
        } catch (err) { toast(err.message || '삭제하지 못했어요'); }
      });
    });
    content.querySelectorAll('[data-add-sentence]').forEach((btn) => {
      btn.addEventListener('click', () => openSentenceModal(Number(btn.dataset.addSentence), null));
    });
    content.querySelectorAll('[data-edit-sentence]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const sentence = findSentence(overview, Number(btn.dataset.editSentence));
        if (sentence) openSentenceModal(sentence.day_id, sentence);
      });
    });
    content.querySelectorAll('[data-del-sentence]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const sentence = findSentence(overview, Number(btn.dataset.delSentence));
        if (!sentence) return;
        if (!window.confirm(`‘${sentence.sentence}’ 문장을 삭제할까요?`)) return;
        try {
          await api(`/api/dad/sentences/${sentence.id}`, { method: 'DELETE', dad: true });
          toast('문장을 삭제했어요');
          await refreshDadView();
        } catch (err) { toast(err.message || '삭제하지 못했어요'); }
      });
    });
  }

  // ---------------------------------------------------------------------------
  // Modals
  // ---------------------------------------------------------------------------

  function closeModal() { modalRoot.innerHTML = ''; }

  function openModal({ title, bodyHtml, submitLabel = '저장', onSubmit }) {
    closeModal();
    const wrap = document.createElement('div');
    wrap.className = 'modal-backdrop';
    wrap.innerHTML = `
      <div class="modal" role="dialog" aria-modal="true" aria-label="${esc(title)}">
        <div class="modal-head">
          <h3>${esc(title)}</h3>
          <button type="button" class="icon-btn" id="modal-close" aria-label="닫기">✕</button>
        </div>
        <form id="modal-form" novalidate>
          <div class="modal-body">${bodyHtml}</div>
          <div class="modal-error" id="modal-error"></div>
          <div class="modal-actions">
            <button type="button" class="btn btn-ghost" id="modal-cancel">취소</button>
            <button type="submit" class="btn btn-primary" id="modal-submit">${esc(submitLabel)}</button>
          </div>
        </form>
      </div>`;
    modalRoot.appendChild(wrap);

    wrap.addEventListener('click', (e) => { if (e.target === wrap) closeModal(); });
    wrap.querySelector('#modal-close').addEventListener('click', closeModal);
    wrap.querySelector('#modal-cancel').addEventListener('click', closeModal);

    const form = wrap.querySelector('#modal-form');
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const submitBtn = wrap.querySelector('#modal-submit');
      const errEl = wrap.querySelector('#modal-error');
      errEl.textContent = '';
      if (submitBtn.disabled) return;
      submitBtn.disabled = true;
      try {
        await onSubmit(form);
        closeModal();
      } catch (err) {
        errEl.textContent = err.message || '저장하지 못했어요.';
      } finally {
        submitBtn.disabled = false;
      }
    });
    const firstInput = wrap.querySelector('input, textarea');
    if (firstInput) setTimeout(() => { try { firstInput.focus(); } catch (e) { /* ignore */ } }, 60);
    return wrap;
  }

  function openDayModal(day) {
    const isEdit = !!day;
    const d = day || {};
    openModal({
      title: isEdit ? `✏️ Day ${day.day_number} 정보 수정` : '＋ 새 Day 만들기',
      submitLabel: isEdit ? '수정 저장' : 'Day 만들기',
      bodyHtml: `
        <label class="field"><span>이모지</span><input name="emoji" maxlength="8" value="${esc(d.emoji || '📘')}" placeholder="📘"></label>
        <label class="field"><span>Day 제목 *</span><input name="title" maxlength="60" value="${esc(d.title || '')}" placeholder="예: 동물과 자연" autocomplete="off"></label>
        <label class="field"><span>영어 부제</span><input name="subtitle" maxlength="60" value="${esc(d.subtitle || '')}" placeholder="예: Animals & Nature" autocomplete="off"></label>
        <label class="field"><span>설명</span><textarea name="description" rows="2" maxlength="300" placeholder="이 Day에서 배우는 내용을 한 줄로">${esc(d.description || '')}</textarea></label>`,
      onSubmit: async (form) => {
        const body = {
          emoji: val(form, 'emoji') || '📘',
          title: val(form, 'title'),
          subtitle: val(form, 'subtitle'),
          description: val(form, 'description'),
        };
        if (!body.title) throw new Error('Day 제목 칸을 채워 주세요.');
        if (isEdit) await api(`/api/dad/days/${day.id}`, { method: 'PATCH', body, dad: true });
        else await api('/api/dad/days', { method: 'POST', body, dad: true });
        toast(isEdit ? 'Day 정보를 수정했어요' : '새 Day를 만들었어요! 이제 단어와 문장을 추가해 보세요.');
        await refreshDadView();
      },
    });
  }

  function openWordModal(dayId, word) {
    const isEdit = !!word;
    openModal({
      title: isEdit ? '✏️ 단어 수정' : '＋ 단어 추가',
      submitLabel: isEdit ? '수정 저장' : '단어 추가',
      bodyHtml: `
        <label class="field"><span>영어 단어 *</span><input name="en" maxlength="60" value="${esc(word ? word.en : '')}" placeholder="예: usually" autocomplete="off"></label>
        <label class="field"><span>한국어 뜻 *</span><input name="ko" maxlength="80" value="${esc(word ? word.ko : '')}" placeholder="예: 보통, 대개" autocomplete="off"></label>
        <label class="field"><span>예문 (선택)</span><input name="example" maxlength="200" value="${esc(word ? word.example : '')}" placeholder="예: I usually walk to school." autocomplete="off"></label>
        <label class="field"><span>예문 뜻 (선택)</span><input name="example_ko" maxlength="200" value="${esc(word ? word.example_ko : '')}" placeholder="예: 나는 보통 걸어서 학교에 간다." autocomplete="off"></label>`,
      onSubmit: async (form) => {
        const body = {
          en: val(form, 'en'),
          ko: val(form, 'ko'),
          example: val(form, 'example'),
          example_ko: val(form, 'example_ko'),
        };
        if (!body.en) throw new Error('영어 단어 칸을 채워 주세요.');
        if (!body.ko) throw new Error('한국어 뜻 칸을 채워 주세요.');
        if (isEdit) await api(`/api/dad/words/${word.id}`, { method: 'PATCH', body, dad: true });
        else await api(`/api/dad/days/${dayId}/words`, { method: 'POST', body, dad: true });
        toast(isEdit ? '단어를 수정했어요' : '단어를 추가했어요');
        await refreshDadView();
      },
    });
  }

  function parseChunksText(text) {
    const trimmed = (text || '').trim();
    if (!trimmed) return null;
    const parts = trimmed.split(/\n|\s+\/\s+/).map((s) => s.trim()).filter(Boolean);
    return parts.map((line) => {
      const m = line.match(/^(.+?)\s*(?:=|=>|→|::)\s*(.+)$/);
      if (!m) return { en: line, ko: '' };
      return { en: m[1].trim(), ko: m[2].trim() };
    });
  }

  function openSentenceModal(dayId, sentence) {
    const isEdit = !!sentence;
    const s = sentence || {};
    const chunksText = isEdit ? (s.chunks || []).map((c) => `${c.en} = ${c.ko}`).join('\n') : '';
    const blocksText = isEdit ? (s.word_blocks || []).join(' / ') : '';
    const wrap = openModal({
      title: isEdit ? '✏️ 문장 수정' : '＋ 문장 추가',
      submitLabel: isEdit ? '수정 저장' : '문장 추가',
      bodyHtml: `
        <label class="field"><span>영어 문장 *</span><input name="sentence" maxlength="300" value="${esc(s.sentence || '')}" placeholder="예: I usually eat a big sandwich after school." autocomplete="off"></label>
        <label class="field"><span>한국어 뜻 *</span><input name="korean" maxlength="300" value="${esc(s.korean || '')}" placeholder="예: 나는 보통 방과 후에 큰 샌드위치를 먹는다." autocomplete="off"></label>
        <label class="field">
          <span>어순 블록 <small>(비워 두면 단어별로 자동으로 나눠요. 직접 나눌 땐 <b>/</b> 로 구분)</small></span>
          <div class="field-row">
            <input name="word_blocks" maxlength="1000" value="${esc(blocksText)}" placeholder="I / usually / eat / a big sandwich / after school." autocomplete="off">
            <button type="button" class="btn btn-ghost btn-sm" id="auto-blocks">단어별로 나누기</button>
          </div>
        </label>
        <label class="field"><span>문장구조 힌트 <small>(블록 수만큼 <b>+</b> 로 나누면 자리 안내가 더 정확해져요)</small></span><input name="structure_hint" maxlength="300" value="${esc(s.structure_hint || '')}" placeholder="누가(주어) + 얼마나 자주 + 무엇을 한다(동사) + 무엇을(목적어) + 언제" autocomplete="off"></label>
        <label class="field"><span>문법 한 줄 설명</span><input name="grammar_point" maxlength="500" value="${esc(s.grammar_point || '')}" placeholder="11살도 이해하는 쉬운 한 줄 설명" autocomplete="off"></label>
        <label class="field">
          <span>직독직해 청크 <small>(한 줄에 하나씩 <b>영어 = 한국어 뜻</b>. <b>/</b> 로 구분해도 돼요. 비워 두면 문장 전체를 한 청크로 해요)</small></span>
          <textarea name="chunks" rows="4" placeholder="I usually eat = 나는 보통 먹는다&#10;a big sandwich = 큰 샌드위치를&#10;after school. = 방과 후에">${esc(chunksText)}</textarea>
        </label>`,
      onSubmit: async (form) => {
        const sentenceText = val(form, 'sentence');
        const korean = val(form, 'korean');
        if (!sentenceText) throw new Error('영어 문장 칸을 채워 주세요.');
        if (!korean) throw new Error('한국어 뜻 칸을 채워 주세요.');
        const blocksRaw = val(form, 'word_blocks');
        const wordBlocks = blocksRaw ? blocksRaw.split('/').map((x) => x.trim()).filter(Boolean) : [];
        const chunks = parseChunksText(val(form, 'chunks'));
        if (chunks && chunks.some((c) => !c.ko)) {
          throw new Error('청크는 한 줄에 “영어 = 한국어 뜻” 형식으로 써 주세요.');
        }
        const body = {
          sentence: sentenceText,
          korean,
          structure_hint: val(form, 'structure_hint'),
          grammar_point: val(form, 'grammar_point'),
          word_blocks: wordBlocks,
          chunks: chunks || [],
        };
        if (isEdit) await api(`/api/dad/sentences/${sentence.id}`, { method: 'PATCH', body, dad: true });
        else await api(`/api/dad/days/${dayId}/sentences`, { method: 'POST', body, dad: true });
        toast(isEdit ? '문장을 수정했어요' : '문장을 추가했어요');
        await refreshDadView();
      },
    });
    wrap.querySelector('#auto-blocks')?.addEventListener('click', () => {
      const input = wrap.querySelector('[name="sentence"]');
      const blocksInput = wrap.querySelector('[name="word_blocks"]');
      const text = (input.value || '').trim();
      if (!text) { input.focus(); return; }
      blocksInput.value = text.split(/\s+/).join(' / ');
    });
  }

  // ---------------------------------------------------------------------------
  // Dad — settings tab
  // ---------------------------------------------------------------------------

  function dadSettingsHtml(overview) {
    const s = overview.summary;
    return `
      <div class="dad-tab-body settings-tab">
        ${s.pin_is_default ? '<div class="warn-box">⚠️ 아직 <b>기본 PIN</b>을 쓰고 있어요. 아이가 알기 쉬우니 아래에서 새 PIN으로 바꿔 주세요!</div>' : ''}
        <section class="dash-card settings-card">
          <h3>🔑 아빠 PIN 바꾸기</h3>
          <p class="muted">4자리 숫자로 PIN을 바꿀 수 있어요. PIN은 화면에 다시 보여 주지 않으니 꼭 기억해 주세요.</p>
          <form id="pin-form" class="pin-form" novalidate>
            <label class="field"><span>지금 PIN</span><input type="password" name="current_pin" inputmode="numeric" maxlength="4" autocomplete="current-password"></label>
            <label class="field"><span>새 PIN (4자리 숫자)</span><input type="password" name="new_pin" inputmode="numeric" maxlength="4" autocomplete="new-password"></label>
            <label class="field"><span>새 PIN 한 번 더</span><input type="password" name="confirm_pin" inputmode="numeric" maxlength="4" autocomplete="new-password"></label>
            <div class="form-error" id="pin-form-error"></div>
            <button type="submit" class="btn btn-primary">PIN 바꾸기</button>
          </form>
        </section>
        <section class="dash-card settings-card">
          <h3>📱 기기 · 로그인</h3>
          <p class="muted">PIN을 확인하면 이 기기에서는 <b>30일 동안</b> 다시 묻지 않아요. 공용 기기라면 로그아웃해 주세요.</p>
          <button type="button" class="btn btn-ghost danger" id="dad-logout">로그아웃</button>
        </section>
        <section class="dash-card settings-card">
          <h3>ℹ️ 앱 정보</h3>
          <p class="muted">Eddy's English Lab · 아이 이름: <b>${esc(s.kid_name || 'Eddy')}</b><br>학습 데이터는 서버 데이터베이스에 저장되어 아이와 아빠의 기기에서 함께 보여요.</p>
        </section>
      </div>`;
  }

  function bindDadSettingsTab(content) {
    content.querySelector('#pin-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const form = e.target;
      const errEl = content.querySelector('#pin-form-error');
      errEl.textContent = '';
      const cur = val(form, 'current_pin');
      const neu = val(form, 'new_pin');
      const conf = val(form, 'confirm_pin');
      if (!/^\d{4}$/.test(cur)) { errEl.textContent = '지금 PIN 4자리를 입력해 주세요.'; return; }
      if (!/^\d{4}$/.test(neu)) { errEl.textContent = '새 PIN은 4자리 숫자로 정해 주세요.'; return; }
      if (neu !== conf) { errEl.textContent = '새 PIN 두 번 입력이 서로 달라요.'; return; }
      try {
        await api('/api/dad/pin', { method: 'POST', body: { current_pin: cur, new_pin: neu }, dad: true });
        toast('PIN을 바꿨어요! 다음부터 새 PIN으로 들어오세요 🔑');
        form.reset();
        await refreshDadView();
      } catch (err) { errEl.textContent = err.message || 'PIN을 바꾸지 못했어요.'; }
    });
    content.querySelector('#dad-logout')?.addEventListener('click', async () => {
      try { await api('/api/dad/logout', { method: 'POST', dad: true }); } catch (e) { /* ignore */ }
      setDadToken('');
      state.dadOverview = null;
      toast('로그아웃했어요');
      navigate('#/');
    });
  }

  // ---------------------------------------------------------------------------
  // Global listeners & boot
  // ---------------------------------------------------------------------------

  app.addEventListener('click', (e) => {
    const goEl = e.target.closest('[data-go]');
    if (goEl && app.contains(goEl)) {
      e.preventDefault();
      navigate(goEl.dataset.go);
      return;
    }
    const sayEl = e.target.closest('[data-say]');
    if (sayEl && app.contains(sayEl)) {
      e.preventDefault();
      speak(sayEl.dataset.say);
    }
  });

  window.addEventListener('hashchange', () => { route(); });

  if (!location.hash) location.hash = '#/';
  route();
})();
