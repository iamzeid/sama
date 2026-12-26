(() => {
  "use strict";

  const REQUEST_TIMEOUT_MS = 30000;
  const PROGRESS_STORAGE_KEY = "linguaspeak_progress_v1";
  const THEME_STORAGE_KEY = "color-scheme";
  const SFX_STORAGE_KEY = "linguaspeak_sfx_muted_v1";

  /* Subtle Web Audio sound effects (zero external assets) */
  const sfx = (() => {
    let ctx = null;
    let muted = false;
    try {
      muted = localStorage.getItem(SFX_STORAGE_KEY) === "1";
    } catch {}

    function getCtx() {
      if (muted) return null;
      const AudioCtor = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtor) return null;
      if (!ctx) {
        try {
          ctx = new AudioCtor();
        } catch {
          return null;
        }
      }
      if (ctx.state === "suspended") {
        ctx.resume().catch(() => {});
      }
      return ctx;
    }

    function playTone(ac, { freq, endFreq = null, start = 0, duration = 0.12, type = "sine", gain = 0.08 }) {
      const now = ac.currentTime + start;
      const osc = ac.createOscillator();
      const vol = ac.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, now);
      if (endFreq !== null) {
        osc.frequency.exponentialRampToValueAtTime(Math.max(20, endFreq), now + duration);
      }
      vol.gain.setValueAtTime(0.0001, now);
      vol.gain.linearRampToValueAtTime(gain, now + Math.min(0.014, duration * 0.25));
      vol.gain.exponentialRampToValueAtTime(0.0001, now + duration);
      osc.connect(vol);
      vol.connect(ac.destination);
      osc.start(now);
      osc.stop(now + duration + 0.02);
    }

    function syncUI() {
      const root = document.documentElement;
      if (muted) {
        root.setAttribute("data-sfx", "muted");
      } else {
        root.removeAttribute("data-sfx");
      }
      const label = muted ? "Unmute sound effects" : "Mute sound effects";
      document.querySelectorAll(".sfx-toggle").forEach((btn) => {
        btn.setAttribute("aria-pressed", String(muted));
        btn.setAttribute("aria-label", label);
        btn.setAttribute("title", label);
        const sr = btn.querySelector(".sr-only");
        if (sr) sr.textContent = label;
      });
    }

    return {
      isMuted() {
        return muted;
      },
      syncUI,
      setMuted(val) {
        muted = Boolean(val);
        try {
          if (muted) {
            localStorage.setItem(SFX_STORAGE_KEY, "1");
          } else {
            localStorage.removeItem(SFX_STORAGE_KEY);
          }
        } catch {}
        syncUI();
      },
      toggle() {
        this.setMuted(!muted);
        if (!muted) this.tap();
      },
      tap() {
        const ac = getCtx();
        if (!ac) return;
        playTone(ac, { freq: 520, endFreq: 660, duration: 0.06, type: "triangle", gain: 0.05 });
      },
      theme(toDark) {
        const ac = getCtx();
        if (!ac) return;
        playTone(ac, {
          freq: toDark ? 500 : 440,
          endFreq: toDark ? 340 : 620,
          duration: 0.08,
          type: "sine",
          gain: 0.05,
        });
      },
      micStart() {
        const ac = getCtx();
        if (!ac) return;
        playTone(ac, { freq: 523.25, endFreq: 659.25, duration: 0.085, type: "sine", gain: 0.07 });
        playTone(ac, { freq: 783.99, start: 0.06, duration: 0.09, type: "sine", gain: 0.065 });
      },
      micStop() {
        const ac = getCtx();
        if (!ac) return;
        playTone(ac, { freq: 620, endFreq: 420, duration: 0.1, type: "sine", gain: 0.06 });
      },
      good() {
        const ac = getCtx();
        if (!ac) return;
        playTone(ac, { freq: 523.25, start: 0, duration: 0.13, type: "triangle", gain: 0.085 });
        playTone(ac, { freq: 659.25, start: 0.075, duration: 0.14, type: "triangle", gain: 0.085 });
        playTone(ac, { freq: 783.99, start: 0.15, duration: 0.24, type: "sine", gain: 0.09 });
      },
      almost() {
        const ac = getCtx();
        if (!ac) return;
        playTone(ac, { freq: 440, start: 0, duration: 0.12, type: "triangle", gain: 0.075 });
        playTone(ac, { freq: 554.37, start: 0.09, duration: 0.18, type: "sine", gain: 0.075 });
      },
      retry() {
        const ac = getCtx();
        if (!ac) return;
        playTone(ac, { freq: 293.66, endFreq: 261.63, start: 0, duration: 0.13, type: "triangle", gain: 0.07 });
        playTone(ac, { freq: 220, endFreq: 196, start: 0.11, duration: 0.18, type: "triangle", gain: 0.065 });
      },
      complete() {
        const ac = getCtx();
        if (!ac) return;
        const notes = [523.25, 659.25, 783.99, 1046.5];
        notes.forEach((f, idx) => {
          playTone(ac, {
            freq: f,
            start: idx * 0.085,
            duration: idx === notes.length - 1 ? 0.36 : 0.15,
            type: idx === notes.length - 1 ? "sine" : "triangle",
            gain: 0.085,
          });
        });
      },
      callConnect() {
        const ac = getCtx();
        if (!ac) return;
        playTone(ac, { freq: 587.33, start: 0, duration: 0.12, type: "sine", gain: 0.065 });
        playTone(ac, { freq: 880, start: 0.09, duration: 0.2, type: "sine", gain: 0.065 });
      },
      callEnd() {
        const ac = getCtx();
        if (!ac) return;
        playTone(ac, { freq: 440, start: 0, duration: 0.11, type: "sine", gain: 0.06 });
        playTone(ac, { freq: 329.63, start: 0.08, duration: 0.18, type: "sine", gain: 0.055 });
      },
    };
  })();

  /* Local browser storage adapter (swap for DB API calls later) */
  function todayIso() {
    const d = new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
  }

  function defaultProgress() {
    return {
      xp: 0,
      streak: 1,
      last_active_date: todayIso(),
      hearts: 5,
      max_hearts: 5,
      daily_goal_xp: 60,
      daily_xp: 0,
      completed_lessons: [],
      attempts: 0,
      average_accuracy: 0,
      accuracy_sum: 0,
      weak_sounds: {},
      recent_history: [],
    };
  }

  function normalizeProgress(raw) {
    const base = defaultProgress();
    if (!raw || typeof raw !== "object") return base;
    const numKeys = [
      "xp", "streak", "hearts", "max_hearts",
      "daily_goal_xp", "daily_xp", "attempts",
      "average_accuracy", "accuracy_sum",
    ];
    for (const k of numKeys) {
      if (typeof raw[k] === "number" && Number.isFinite(raw[k])) {
        base[k] = Math.max(0, Math.floor(raw[k]));
      }
    }
    if (typeof raw.last_active_date === "string" && raw.last_active_date.trim()) {
      base.last_active_date = raw.last_active_date.trim().slice(0, 10);
    }
    if (Array.isArray(raw.completed_lessons)) {
      base.completed_lessons = raw.completed_lessons.filter((x) => typeof x === "string");
    }
    if (raw.weak_sounds && typeof raw.weak_sounds === "object" && !Array.isArray(raw.weak_sounds)) {
      const cleaned = {};
      for (const [k, v] of Object.entries(raw.weak_sounds)) {
        if (typeof v === "number" && Number.isFinite(v)) cleaned[k] = Math.max(0, Math.floor(v));
      }
      base.weak_sounds = cleaned;
    }
    if (Array.isArray(raw.recent_history)) {
      base.recent_history = raw.recent_history.slice(-10).filter((x) => x && typeof x === "object");
    }
    base.max_hearts = Math.max(1, base.max_hearts);
    base.hearts = Math.min(base.max_hearts, base.hearts);
    return base;
  }

  const progressStore = {
    load() {
      try {
        const raw = localStorage.getItem(PROGRESS_STORAGE_KEY);
        if (!raw) return defaultProgress();
        return normalizeProgress(JSON.parse(raw));
      } catch {
        return defaultProgress();
      }
    },
    save(progress) {
      const clean = normalizeProgress(progress);
      try {
        localStorage.setItem(PROGRESS_STORAGE_KEY, JSON.stringify(clean));
      } catch {
        // Ignore quota / privacy mode failures while keeping in-memory state updated.
      }
      return clean;
    },
    reset() {
      const fresh = defaultProgress();
      try {
        localStorage.setItem(PROGRESS_STORAGE_KEY, JSON.stringify(fresh));
      } catch {}
      return fresh;
    },
  };

  /* App-wide theme controller (respects OS preference, persists explicit override) */
  const colorSchemeMedia = window.matchMedia("(prefers-color-scheme: dark)");

  function getStoredTheme() {
    try {
      const val = localStorage.getItem(THEME_STORAGE_KEY);
      return val === "light" || val === "dark" ? val : null;
    } catch {
      return null;
    }
  }

  function getEffectiveTheme() {
    return getStoredTheme() || (colorSchemeMedia.matches ? "dark" : "light");
  }

  function applyTheme(stored) {
    const meta = document.querySelector('meta[name="color-scheme"]');
    const root = document.documentElement;
    if (stored === "light" || stored === "dark") {
      if (meta) meta.content = stored;
      root.setAttribute("data-theme", stored);
    } else {
      if (meta) meta.content = "light dark";
      root.removeAttribute("data-theme");
    }
    const effective = stored || (colorSchemeMedia.matches ? "dark" : "light");
    const nextLabel = effective === "dark" ? "Switch to light mode" : "Switch to dark mode";
    document.querySelectorAll(".theme-toggle").forEach((btn) => {
      btn.setAttribute("aria-label", nextLabel);
      btn.setAttribute("title", nextLabel);
      const sr = btn.querySelector(".sr-only");
      if (sr) sr.textContent = nextLabel;
    });
  }

  function toggleTheme() {
    const currentEffective = getEffectiveTheme();
    const target = currentEffective === "dark" ? "light" : "dark";
    const systemPref = colorSchemeMedia.matches ? "dark" : "light";
    let nextStored = null;
    try {
      if (target !== systemPref) {
        localStorage.setItem(THEME_STORAGE_KEY, target);
        nextStored = target;
      } else {
        localStorage.removeItem(THEME_STORAGE_KEY);
        nextStored = null;
      }
    } catch {
      nextStored = target;
    }
    applyTheme(nextStored);
    sfx.theme(target === "dark");
  }

  /* App State */
  const state = {
    units: [],
    lessons: [],
    progress: progressStore.load(),
    activeLessonId: null,
    currentLesson: null,
    exerciseIndex: 0,
    scores: [],
    lessonXp: 0,
    lastTranscript: "",
    showHints: false,
    submitting: false,
    recording: false,
    recognition: null,
    audioCtx: null,
    analyser: null,
    stream: null,
    rafId: null,
    waveformToken: 0,
    s2sWs: null,
    s2sReady: false,
    s2sStreaming: false,
    s2sIntentionalClose: false,
    s2sStream: null,
    s2sAudioCtx: null,
    s2sProcessor: null,
    s2sMicToken: 0,
    s2sTurns: 0,
    s2sUserEngaged: false,
    s2sTurnUserSpeechFrames: 0,
    s2sAwaitingGreeting: false,
    s2sTurnCompletePendingPlayback: false,
    s2sMicMutedByUser: false,
    s2sMicUnavailable: false,
    s2sPhase: "connecting",
    s2sSaving: false,
    s2sPendingSave: null,
    s2sMessages: [],
    s2sActiveUserIdx: null,
    s2sActiveAssistantIdx: null,
    showCaptions: true,
    playbackCtx: null,
    playbackSources: [],
    nextPlayTime: 0,
  };

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const $ = (id) => document.getElementById(id);

  const views = {
    home: $("viewHome"),
    lesson: $("viewLesson"),
    call: $("viewCall"),
    complete: $("viewComplete"),
  };

  function showView(name) {
    Object.entries(views).forEach(([key, node]) => {
      node.classList.toggle("hidden", key !== name);
    });
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  async function fetchWithTimeout(url, options = {}, timeoutMs = REQUEST_TIMEOUT_MS) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await fetch(url, { ...options, signal: controller.signal });
    } finally {
      clearTimeout(timer);
    }
  }

  async function parseJsonResponse(res) {
    const raw = await res.text();
    if (!raw) return {};
    try {
      return JSON.parse(raw);
    } catch {
      return { detail: raw.slice(0, 240) };
    }
  }

  function formatFetchError(err, fallback) {
    if (err && err.name === "AbortError") {
      return "Request timed out. Please try again.";
    }
    return fallback;
  }

  function saveProgressLocally(updated) {
    state.progress = progressStore.save(updated);
    updateStats();
  }

  function updateStats() {
    const p = state.progress || defaultProgress();
    $("homeStreak").textContent = p.streak ?? 1;
    $("homeXp").textContent = p.xp ?? 0;
    $("homeHearts").textContent = p.hearts ?? 5;
    $("lessonHearts").textContent = p.hearts ?? 5;
    $("completeStreak").textContent = p.streak ?? 1;

    const goal = Math.max(1, p.daily_goal_xp ?? 60);
    const dailyXp = p.last_active_date === todayIso() ? (p.daily_xp ?? 0) : 0;
    const pct = Math.min(100, Math.round((dailyXp / goal) * 100));
    $("dailyGoalText").textContent = `${dailyXp} / ${goal} XP`;
    $("dailyGoalFill").style.width = `${pct}%`;
    const bar = $("dailyGoalBar");
    bar.setAttribute("aria-valuemax", String(goal));
    bar.setAttribute("aria-valuenow", String(dailyXp));

    const completedSet = new Set(p.completed_lessons || []);
    const doneCount = state.lessons.filter((l) => completedSet.has(l.id)).length;
    $("completedCountBadge").textContent = `${doneCount} / ${state.lessons.length} lessons`;

    const avgEl = $("avgAccuracyText");
    const goalFoot = $("goalFoot");
    const hasAvg = (p.attempts ?? 0) > 0;
    if (hasAvg) {
      avgEl.textContent = `Avg accuracy: ${p.average_accuracy ?? 0}%`;
    }
    avgEl.classList.toggle("hidden", !hasAvg);
    if (goalFoot) goalFoot.classList.toggle("hidden", !hasAvg);
  }

  function flattenLessons(units) {
    const out = [];
    for (const unit of units || []) {
      for (const lesson of unit.lessons || []) {
        out.push({
          ...lesson,
          unit_id: unit.id,
          unit_title: unit.title,
          unit_color: unit.color || "#58cc02",
        });
      }
    }
    return out;
  }

  function renderPath() {
    const completed = new Set(state.progress.completed_lessons || []);
    const list = $("pathList");
    list.innerHTML = "";

    let foundActive = false;
    state.activeLessonId = null;

    for (const unit of state.units) {
      const section = document.createElement("section");
      section.className = "unit-section";
      section.style.setProperty("--unit-color", unit.color || "#58cc02");

      const unitLessons = unit.lessons || [];
      const unitDone = unitLessons.filter((l) => completed.has(l.id)).length;

      const banner = document.createElement("div");
      banner.className = "unit-banner";
      const bannerText = document.createElement("div");
      bannerText.className = "unit-banner-text";
      const h2 = document.createElement("h2");
      h2.textContent = unit.title;
      const desc = document.createElement("p");
      desc.textContent = unit.description || "";
      bannerText.appendChild(h2);
      if (unit.description) bannerText.appendChild(desc);

      const countBadge = document.createElement("span");
      countBadge.className = "unit-count";
      countBadge.textContent = `${unitDone} / ${unitLessons.length}`;

      banner.appendChild(bannerText);
      banner.appendChild(countBadge);
      section.appendChild(banner);

      const nodesWrap = document.createElement("div");
      nodesWrap.className = "unit-nodes";

      unitLessons.forEach((lessonRaw, idx) => {
        const lesson = { ...lessonRaw, unit_title: unit.title, unit_color: unit.color };
        const isDone = completed.has(lesson.id);
        let status = "locked";
        if (isDone) {
          status = "done";
        } else if (!foundActive) {
          status = "active";
          foundActive = true;
          state.activeLessonId = lesson.id;
        }

        const wrap = document.createElement("div");
        const offsetClass = idx % 3 === 1 ? "offset-right" : idx % 3 === 2 ? "offset-left" : "";
        wrap.className = `node-wrap ${offsetClass} ${status === "locked" ? "is-locked" : ""}`;

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `path-node ${status}`;
        if (lesson.mode === "roleplay") btn.classList.add("max");
        btn.disabled = status === "locked";
        btn.setAttribute(
          "aria-label",
          status === "locked"
            ? `${lesson.title} (locked)`
            : `${lesson.title}${isDone ? " (completed, tap to replay)" : ""}`
        );
        btn.textContent = isDone ? "✓" : status === "locked" ? "🔒" : lesson.icon || "🎯";
        btn.addEventListener("click", () => {
          if (status !== "locked") openLesson(lesson);
        });

        const label = document.createElement("span");
        label.className = "node-label";
        label.textContent = lesson.title;
        if (lesson.mode === "roleplay") {
          const badge = document.createElement("span");
          badge.className = "mode-badge";
          badge.textContent = "MAX";
          label.appendChild(badge);
        }

        const xp = document.createElement("span");
        xp.className = "node-xp";
        xp.textContent = isDone ? "Completed · Replay" : `+${lesson.xp_reward || 20} XP`;

        wrap.appendChild(btn);
        wrap.appendChild(label);
        wrap.appendChild(xp);
        nodesWrap.appendChild(wrap);
      });

      section.appendChild(nodesWrap);
      list.appendChild(section);
    }

    if (!foundActive && state.lessons.length) {
      state.activeLessonId = state.lessons[0].id;
    }

    const active = state.lessons.find((l) => l.id === state.activeLessonId) || state.lessons[0];
    $("startNextBtn").textContent = !active
      ? "Start Lesson"
      : active.mode === "roleplay"
        ? `Call Max · ${active.title}`
        : `Start · ${active.title}`;
    updateStats();
  }

  function showHomeNotice(message) {
    const banner = $("homeNotice");
    if (!banner) return;
    banner.textContent = message;
    banner.classList.toggle("hidden", !message);
  }

  function speakBrowser(text, rate = 1.0) {
    if (!("speechSynthesis" in window) || !text) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "en-US";
    u.rate = rate;
    window.speechSynthesis.speak(u);
  }

  function openLesson(lesson) {
    sfx.tap();
    state.currentLesson = lesson;
    state.exerciseIndex = 0;
    state.scores = [];
    state.lessonXp = 0;
    state.lastTranscript = "";
    state.submitting = false;

    if (lesson.mode === "roleplay") {
      openLiveCall(lesson);
      return;
    }

    $("feedbackSheet").classList.add("hidden");
    showView("lesson");
    renderCard();
  }

  function renderHints(ex) {
    const strip = $("cardHints");
    const stressEl = $("cardStress");
    const ipaEl = $("cardIpa");
    const toggleBtn = $("hintToggleBtn");
    const hasHints = Boolean((ex && ex.stress) || (ex && ex.ipa));

    toggleBtn.classList.toggle("hidden", !hasHints);
    toggleBtn.setAttribute("aria-pressed", String(state.showHints && hasHints));
    strip.classList.toggle("hidden", !hasHints || !state.showHints);
    stressEl.textContent = ex && ex.stress ? `Stress: ${ex.stress}` : "";
    stressEl.classList.toggle("hidden", !(ex && ex.stress));
    ipaEl.textContent = ex && ex.ipa ? ex.ipa : "";
    ipaEl.classList.toggle("hidden", !(ex && ex.ipa));
  }

  function renderCard() {
    const lesson = state.currentLesson;
    const exercises = lesson.exercises || [];
    const ex = exercises[state.exerciseIndex] || {};
    const pct = Math.round((state.exerciseIndex / Math.max(exercises.length, 1)) * 100);

    state.lastTranscript = "";
    state.submitting = false;
    $("micBtn").disabled = !SpeechRecognition;
    $("lessonProgressFill").style.width = `${pct}%`;
    $("lessonStepText").textContent = `${state.exerciseIndex + 1} / ${Math.max(exercises.length, 1)}`;
    $("cardLessonBadge").textContent = lesson.title;
    $("cardPrompt").textContent = ex.prompt || "Say this aloud";
    $("cardPhrase").textContent = ex.target || "";
    renderHints(ex);

    $("micStatus").textContent = SpeechRecognition ? "Tap to speak" : "Voice input isn't supported here";
    $("feedbackSheet").classList.add("hidden");
    $("explainBox").classList.add("hidden");
    $("explainBox").textContent = "";
    $("wordChips").classList.add("hidden");
    $("wordChips").innerHTML = "";
  }

  function renderWordChips(words) {
    const wrap = $("wordChips");
    wrap.innerHTML = "";
    if (!Array.isArray(words) || !words.length) {
      wrap.classList.add("hidden");
      return;
    }
    for (const w of words) {
      const span = document.createElement("span");
      span.className = `word-chip ${w.status || "correct"}`;
      if (w.status === "extra") {
        span.textContent = `+${w.spoken}`;
      } else if (w.status === "missed") {
        span.textContent = w.target || w.spoken;
      } else {
        span.textContent = w.target || w.spoken;
      }
      wrap.appendChild(span);
    }
    wrap.classList.remove("hidden");
  }

  function showFeedback(data) {
    const report = data.pronunciation_report || { accuracy_score: 0, coaching_tip: "" };
    const score = report.accuracy_score ?? 0;
    state.scores.push(score);
    state.lessonXp += data.last_xp_gained || 0;
    if (data.progress) {
      saveProgressLocally(data.progress);
    }

    const sheet = $("feedbackSheet");
    sheet.classList.remove("hidden", "good", "almost", "retry");
    $("sheetScore").textContent = `${score}%`;
    $("sheetScore").classList.remove("hidden");

    if (score >= 85) {
      sheet.classList.add("good");
      $("sheetIcon").textContent = "✓";
      $("sheetTitle").textContent = "Nice!";
      $("explainBtn").classList.add("hidden");
      sfx.good();
    } else if (score >= 60) {
      sheet.classList.add("almost");
      $("sheetIcon").textContent = "✦";
      $("sheetTitle").textContent = "Almost!";
      $("explainBtn").classList.remove("hidden");
      sfx.almost();
    } else {
      sheet.classList.add("retry");
      $("sheetIcon").textContent = "↻";
      $("sheetTitle").textContent = "Try again";
      $("explainBtn").classList.remove("hidden");
      sfx.retry();
    }

    renderWordChips(report.words);
    $("sheetMessage").textContent = report.coaching_tip || "";
    $("explainBox").classList.add("hidden");
  }

  function showError(message) {
    sfx.retry();
    const sheet = $("feedbackSheet");
    sheet.classList.remove("hidden", "good", "almost");
    sheet.classList.add("retry");
    $("sheetIcon").textContent = "!";
    $("sheetTitle").textContent = "Error";
    $("sheetScore").classList.add("hidden");
    $("wordChips").classList.add("hidden");
    $("sheetMessage").textContent = message;
    $("explainBtn").classList.add("hidden");
    $("explainBox").classList.add("hidden");
  }

  async function submitDrill(transcript) {
    const text = (transcript || "").trim();
    if (!text || state.submitting || !state.currentLesson) return;

    state.submitting = true;
    state.lastTranscript = text;
    const ex = state.currentLesson.exercises[state.exerciseIndex];

    $("micBtn").disabled = true;
    $("micStatus").textContent = "Checking…";
    try {
      const res = await fetchWithTimeout("/api/turn", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          intent: "speak_drill",
          lesson_id: state.currentLesson.id,
          exercise_index: state.exerciseIndex,
          target_phrase: ex.target,
          user_transcript: text,
          progress: progressStore.load(),
        }),
      });
      const data = await parseJsonResponse(res);
      $("micStatus").textContent = "";
      if (!res.ok) {
        showError(data.detail || "Couldn't check your answer.");
        return;
      }
      showFeedback(data);
    } catch (err) {
      $("micStatus").textContent = "";
      showError(formatFetchError(err, "Couldn't connect right now. Please try again."));
    } finally {
      state.submitting = false;
      $("micBtn").disabled = !SpeechRecognition;
    }
  }

  async function requestExplain() {
    if (!state.currentLesson || !state.lastTranscript) return;
    const ex = state.currentLesson.exercises[state.exerciseIndex];
    const btn = $("explainBtn");
    btn.disabled = true;
    $("explainBox").textContent = "Thinking…";
    $("explainBox").classList.remove("hidden");
    try {
      const res = await fetchWithTimeout("/api/turn", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          intent: "explain",
          lesson_id: state.currentLesson.id,
          exercise_index: state.exerciseIndex,
          target_phrase: ex.target,
          user_transcript: state.lastTranscript,
          progress: progressStore.load(),
        }),
      });
      const data = await parseJsonResponse(res);
      $("explainBox").textContent = res.ok
        ? (data.final_response || "No extra explanation available.")
        : (data.detail || "Explain failed.");
    } catch (err) {
      $("explainBox").textContent = formatFetchError(err, "Couldn't connect right now. Please try again.");
    } finally {
      btn.disabled = false;
    }
  }

  function advanceAfterFeedback() {
    sfx.tap();
    const total = state.currentLesson.exercises.length;
    if (state.exerciseIndex + 1 < total) {
      state.exerciseIndex += 1;
      renderCard();
    } else {
      finishLesson();
    }
  }

  async function saveS2sCompletion(payload) {
    const res = await fetchWithTimeout("/api/s2s/complete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...payload,
        progress: progressStore.load(),
      }),
    });
    const data = await parseJsonResponse(res);
    if (!res.ok || !data.progress || data.lesson_completed === false) {
      throw new Error(data.detail || "Could not save lesson completion.");
    }
    saveProgressLocally(data.progress);
    state.lessonXp = data.last_xp_gained || state.lessonXp;
    state.s2sPendingSave = null;
    renderPath();
    return data;
  }

  function showCompleteView({ title, subtitle, showRetry = false, xp = null, acc = null }) {
    const avg = acc !== null
      ? acc
      : (state.scores.length
          ? Math.round(state.scores.reduce((a, b) => a + b, 0) / state.scores.length)
          : 0);
    $("lessonProgressFill").style.width = "100%";
    $("completeTitle").textContent = title || "Lesson complete!";
    const sub = $("completeSubtitle");
    sub.textContent = subtitle || "";
    sub.classList.toggle("hidden", !subtitle);
    $("completeRetryBtn").classList.toggle("hidden", !showRetry);
    $("completeXp").textContent = `+${xp !== null ? xp : state.lessonXp}`;
    $("completeAcc").textContent = `${avg}%`;
    $("completeStreak").textContent = state.progress.streak ?? 1;
    showView("complete");
  }

  async function finishLesson() {
    if (state.s2sSaving) return;
    const lesson = state.currentLesson;
    const wasRoleplay = Boolean(lesson && lesson.mode === "roleplay");
    const lessonId = lesson ? lesson.id : null;
    const effectiveTurns = state.s2sTurns > 0 ? state.s2sTurns : (state.s2sUserEngaged ? 1 : 0);

    if (wasRoleplay && effectiveTurns === 0) {
      showCallNotice(
        "Say at least one message to Max so this lesson can be marked finished.",
        [
          {
            label: "Keep Talking",
            className: "pill-btn primary",
            onClick: () => {
              hideCallNotice();
              if (state.s2sReady && state.s2sPhase === "paused" && !state.s2sMicUnavailable) {
                startS2sMicStream(true);
              }
            },
          },
          {
            label: "Exit Without Saving",
            className: "pill-btn",
            onClick: () => {
              sfx.callEnd();
              hideCallNotice();
              closeS2s();
              renderPath();
              showView("home");
            },
          },
        ],
        "warn"
      );
      return;
    }

    stopRecording();
    closeS2s();

    if (wasRoleplay && lessonId) {
      state.s2sSaving = true;
      const endBtn = $("callEndBtn");
      endBtn.disabled = true;
      endBtn.textContent = "Saving…";
      const payload = { lesson_id: lessonId, turns: effectiveTurns };
      try {
        const data = await saveS2sCompletion(payload);
        const title = data.lesson_title || lesson.title;
        sfx.complete();
        showCompleteView({
          title: "Lesson complete!",
          subtitle: `${title} is now marked complete.`,
          acc: 95,
        });
      } catch (err) {
        sfx.retry();
        state.s2sPendingSave = payload;
        showCompleteView({
          title: "Almost done!",
          subtitle: `${err && err.message ? err.message : "Could not save your progress."} Tap Retry Save to finish.`,
          showRetry: true,
          acc: 95,
        });
      } finally {
        state.s2sSaving = false;
        endBtn.disabled = false;
        updateCallProgressUI();
      }
      return;
    }

    sfx.complete();
    showCompleteView({
      title: "Lesson complete!",
      subtitle: lesson ? `${lesson.title} is done.` : "",
    });
  }

  /* Waveform helpers */
  async function startWaveform() {
    const token = ++state.waveformToken;
    const bars = Array.from($("waveform").querySelectorAll("span"));
    $("waveform").classList.add("active");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!state.recording || token !== state.waveformToken) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state === "suspended") {
        await ctx.resume().catch(() => {});
      }
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 64;
      src.connect(analyser);
      const buf = new Uint8Array(analyser.frequencyBinCount);

      state.stream = stream;
      state.audioCtx = ctx;
      state.analyser = analyser;

      const draw = () => {
        if (!state.recording || !state.analyser || token !== state.waveformToken) return;
        state.analyser.getByteFrequencyData(buf);
        bars.forEach((b, i) => {
          b.style.height = `${7 + Math.round(((buf[i % buf.length] || 0) / 255) * 20)}px`;
        });
        state.rafId = requestAnimationFrame(draw);
      };
      draw();
    } catch {
      if (token !== state.waveformToken) return;
      bars.forEach((b, i) => {
        b.style.height = `${10 + (i % 3) * 5}px`;
      });
    }
  }

  function stopWaveform() {
    state.waveformToken += 1;
    $("waveform").classList.remove("active");
    if (state.rafId) {
      cancelAnimationFrame(state.rafId);
      state.rafId = null;
    }
    state.analyser = null;
    if (state.stream) {
      state.stream.getTracks().forEach((t) => t.stop());
      state.stream = null;
    }
    if (state.audioCtx) {
      state.audioCtx.close().catch(() => {});
      state.audioCtx = null;
    }
    $("waveform").querySelectorAll("span").forEach((b) => {
      b.style.height = "7px";
    });
  }

  function stopRecording(suppressEvents = false) {
    if (state.recognition) {
      const rec = state.recognition;
      state.recognition = null;
      if (suppressEvents) {
        rec.onresult = null;
        rec.onend = null;
        rec.onerror = null;
      }
      try { rec.stop(); } catch {}
    }
    state.recording = false;
    $("micBtn").classList.remove("recording");
    $("micIcon").textContent = "🎤";
    stopWaveform();
  }

  function listenOnce(onDone) {
    if (state.submitting) return;
    if (!SpeechRecognition) {
      $("micStatus").textContent = "Voice input isn't supported here.";
      sfx.retry();
      return;
    }
    if (state.recording) {
      sfx.micStop();
      stopRecording(false);
      return;
    }

    const rec = new SpeechRecognition();
    rec.lang = "en-US";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    state.recognition = rec;
    state.recording = true;
    $("micBtn").classList.add("recording");
    $("micIcon").textContent = "⏹";
    $("micStatus").textContent = "Listening…";
    sfx.micStart();
    startWaveform();

    let captured = "";
    let errored = false;
    rec.onresult = (e) => {
      captured = (e.results[0] && e.results[0][0].transcript) || "";
    };
    rec.onend = () => {
      const wasActive = state.recognition === rec;
      if (wasActive || state.recording) stopRecording(true);
      if (captured) {
        onDone(captured);
      } else if (!errored) {
        $("micStatus").textContent = "Didn't catch that. Tap to try again.";
      }
    };
    rec.onerror = (e) => {
      errored = true;
      stopRecording(true);
      sfx.retry();
      const code = (e && e.error) || "";
      if (code === "not-allowed" || code === "service-not-allowed") {
        $("micStatus").textContent = "Microphone blocked. Allow mic access and try again.";
      } else if (code === "no-speech") {
        $("micStatus").textContent = "No speech detected. Tap to try again.";
      } else if (code === "network") {
        $("micStatus").textContent = "Connection issue while listening. Tap to try again.";
      } else {
        $("micStatus").textContent = "Couldn't capture audio. Tap to try again.";
      }
    };
    try {
      rec.start();
    } catch {
      stopRecording(true);
      sfx.retry();
      $("micStatus").textContent = "Could not start the microphone. Tap to try again.";
    }
  }

  /* Native 16kHz PCM16 Speech-to-Speech Streaming (Gemini Live) */
  function downsampleTo16kInt16(float32Buffer, inputRate) {
    const targetRate = 16000;
    if (inputRate === targetRate) {
      const out = new Int16Array(float32Buffer.length);
      for (let i = 0; i < float32Buffer.length; i++) {
        const sample = Math.max(-1, Math.min(1, float32Buffer[i] || 0));
        out[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
      }
      return out.buffer;
    }
    const ratio = inputRate / targetRate;
    const outLen = Math.floor(float32Buffer.length / ratio);
    const out = new Int16Array(outLen);
    for (let i = 0; i < outLen; i++) {
      const pos = i * ratio;
      const idx = Math.floor(pos);
      const frac = pos - idx;
      const s0 = float32Buffer[idx] || 0;
      const s1 = float32Buffer[idx + 1] !== undefined ? float32Buffer[idx + 1] : s0;
      const sample = Math.max(-1, Math.min(1, s0 + (s1 - s0) * frac));
      out[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
    }
    return out.buffer;
  }

  function hideCallNotice() {
    const notice = $("callNotice");
    if (!notice) return;
    notice.classList.add("hidden");
    notice.classList.remove("error");
    $("callNoticeText").textContent = "";
    $("callNoticeActions").innerHTML = "";
  }

  function showCallNotice(text, actions = [], tone = "warn") {
    const notice = $("callNotice");
    if (!notice) return;
    notice.classList.remove("hidden", "error");
    if (tone === "error") notice.classList.add("error");
    $("callNoticeText").textContent = text || "";
    const actionsEl = $("callNoticeActions");
    actionsEl.innerHTML = "";
    for (const act of actions) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = act.className || "pill-btn";
      btn.textContent = act.label;
      btn.addEventListener("click", act.onClick);
      actionsEl.appendChild(btn);
    }
  }

  function setMicLevel(level) {
    const clamped = Math.max(0, Math.min(1, level || 0));
    const wrap = document.querySelector(".call-orb-wrap");
    if (wrap) wrap.style.setProperty("--mic-level", clamped.toFixed(3));
    const orb = $("callOrb");
    if (orb) orb.style.setProperty("--mic-level", clamped.toFixed(3));
  }

  function updateCallProgressUI() {
    const badge = $("callProgressBadge");
    const endBtn = $("callEndBtn");
    const goalHint = $("callGoalHint");
    const turns = state.s2sTurns;
    const readyToFinish = turns > 0 || state.s2sUserEngaged;

    if (badge) {
      badge.classList.toggle("ready", readyToFinish);
      if (turns > 0) {
        badge.textContent = `✓ ${turns} ${turns === 1 ? "turn" : "turns"} · Ready to finish`;
      } else if (state.s2sUserEngaged) {
        badge.textContent = "✓ Spoke with Max · Ready to finish";
      } else {
        badge.textContent = "0 turns · Speak to finish";
      }
    }

    if (goalHint) {
      if (readyToFinish) {
        goalHint.textContent = "Great practice! Keep chatting or tap Finish to earn XP.";
      } else {
        goalHint.textContent = "Have a quick chat with Max to finish this lesson.";
      }
    }

    if (endBtn && !state.s2sSaving) {
      endBtn.classList.toggle("ready", readyToFinish);
      endBtn.textContent = readyToFinish ? "✓ Finish" : "End Call";
    }
  }

  function setCallPhase(phase, statusOverride = "", subOverride = "") {
    state.s2sPhase = phase;
    const orb = $("callOrb");
    const orbWrap = document.querySelector(".call-orb-wrap");
    const icon = $("callOrbIcon");
    const status = $("callStatus");
    const sub = $("callSubStatus");
    const talkBtn = $("callTalkBtn");

    if (orb) {
      orb.className = `call-orb ${phase}`;
      orb.disabled = phase === "connecting" || phase === "error";
    }
    if (orbWrap) {
      orbWrap.classList.toggle("listening", phase === "listening");
    }
    if (phase !== "listening") {
      setMicLevel(0);
    }

    talkBtn.classList.remove("is-listening", "is-interrupt");

    if (phase === "connecting") {
      icon.textContent = "⏳";
      status.textContent = statusOverride || "Connecting to Max…";
      sub.textContent = subOverride || "You'll hear Max greet you in a moment";
      talkBtn.disabled = true;
      talkBtn.textContent = "Connecting…";
    } else if (phase === "thinking") {
      icon.textContent = "💭";
      status.textContent = statusOverride || "Max is thinking…";
      sub.textContent = subOverride || "Just a moment";
      talkBtn.disabled = !state.s2sReady;
      talkBtn.textContent = "Speak";
    } else if (phase === "max-speaking") {
      icon.textContent = "🔊";
      status.textContent = statusOverride || "Max is speaking…";
      sub.textContent = subOverride || "Tap orb or Interrupt to jump in";
      talkBtn.disabled = !state.s2sReady;
      talkBtn.classList.add("is-interrupt");
      talkBtn.textContent = "Interrupt";
    } else if (phase === "listening") {
      icon.textContent = "🎙️";
      status.textContent = statusOverride || "Listening to you…";
      sub.textContent = subOverride || "Pause when done, or tap Send";
      talkBtn.disabled = !state.s2sReady;
      talkBtn.classList.add("is-listening");
      talkBtn.textContent = "Send";
    } else if (phase === "paused") {
      icon.textContent = "🎤";
      status.textContent = statusOverride || "Your turn";
      sub.textContent = subOverride || (state.s2sMicUnavailable ? "Allow microphone access, then tap Speak" : "Tap Speak or the orb to reply");
      talkBtn.disabled = !state.s2sReady;
      talkBtn.textContent = "Speak";
    } else if (phase === "disconnected") {
      icon.textContent = "🔌";
      status.textContent = statusOverride || "Call disconnected";
      sub.textContent = subOverride || (state.s2sTurns > 0 || state.s2sUserEngaged ? "Your progress is kept — reconnect or tap Finish." : "Tap Reconnect to try again.");
      talkBtn.disabled = false;
      talkBtn.textContent = "Reconnect";
    } else if (phase === "error") {
      icon.textContent = "⚠️";
      status.textContent = statusOverride || "Could not connect to Max";
      sub.textContent = subOverride || "Check your connection and try again.";
      talkBtn.disabled = false;
      talkBtn.className = "btn-main call-primary-btn";
      talkBtn.textContent = "Retry";
      if (orb) orb.disabled = false;
    }
  }

  function renderCaptions() {
    const cap = $("callCaptions");
    if (!cap) return;
    cap.innerHTML = "";
    for (const msg of state.s2sMessages) {
      if (!msg.text || !msg.text.trim()) continue;
      const bubble = document.createElement("div");
      bubble.className = `chat-bubble ${msg.role}`;
      const role = document.createElement("span");
      role.className = "chat-role";
      role.textContent = msg.role === "user" ? "You" : "Max";
      const body = document.createElement("span");
      body.textContent = msg.text.trim();
      bubble.appendChild(role);
      bubble.appendChild(body);
      cap.appendChild(bubble);
    }
    cap.scrollTop = cap.scrollHeight;
  }

  function appendCaptionDelta(role, text) {
    if (!text) return;
    if (role === "assistant") {
      if (state.s2sActiveAssistantIdx === null) {
        state.s2sMessages.push({ role: "assistant", text: "" });
        state.s2sActiveAssistantIdx = state.s2sMessages.length - 1;
      }
      state.s2sMessages[state.s2sActiveAssistantIdx].text += text;
    } else {
      if (state.s2sActiveUserIdx === null) {
        state.s2sMessages.push({ role: "user", text: "" });
        state.s2sActiveUserIdx = state.s2sMessages.length - 1;
      }
      state.s2sMessages[state.s2sActiveUserIdx].text += text;
    }
    renderCaptions();
  }

  function stopPlayback() {
    state.s2sTurnCompletePendingPlayback = false;
    for (const src of state.playbackSources) {
      try {
        src.onended = null;
        src.stop();
      } catch {}
    }
    state.playbackSources = [];
    if (state.playbackCtx) {
      state.nextPlayTime = state.playbackCtx.currentTime;
    }
  }

  function closePlaybackCtx() {
    stopPlayback();
    if (state.playbackCtx) {
      state.playbackCtx.close().catch(() => {});
      state.playbackCtx = null;
      state.nextPlayTime = 0;
    }
  }

  async function ensurePlaybackCtx() {
    if (!state.playbackCtx) {
      state.playbackCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 24000 });
      state.nextPlayTime = state.playbackCtx.currentTime;
    }
    if (state.playbackCtx.state === "suspended") {
      await state.playbackCtx.resume().catch(() => {});
    }
    return state.playbackCtx;
  }

  async function ensureS2sMicGraph() {
    if (state.s2sStream && state.s2sAudioCtx && state.s2sProcessor) {
      if (state.s2sAudioCtx.state === "suspended") {
        await state.s2sAudioCtx.resume().catch(() => {});
      }
      return true;
    }
    const token = ++state.s2sMicToken;
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
    if (
      token !== state.s2sMicToken ||
      !state.s2sWs ||
      state.s2sWs.readyState !== WebSocket.OPEN
    ) {
      stream.getTracks().forEach((t) => t.stop());
      return false;
    }
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (ctx.state === "suspended") {
      await ctx.resume().catch(() => {});
    }
    const src = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);

    proc.onaudioprocess = (ev) => {
      if (!state.s2sStreaming || !state.s2sWs || state.s2sWs.readyState !== WebSocket.OPEN) return;
      const input = ev.inputBuffer.getChannelData(0);
      let sumSq = 0;
      for (let i = 0; i < input.length; i++) sumSq += input[i] * input[i];
      const rms = Math.sqrt(sumSq / Math.max(input.length, 1));
      setMicLevel(Math.min(1, rms * 8));
      if (rms > 0.025) {
        state.s2sTurnUserSpeechFrames += 1;
        if (state.s2sTurnUserSpeechFrames >= 3 && !state.s2sUserEngaged) {
          state.s2sUserEngaged = true;
          state.s2sAwaitingGreeting = false;
          updateCallProgressUI();
        }
      }
      if (state.s2sWs.bufferedAmount > 256 * 1024) return;
      const pcm16 = downsampleTo16kInt16(input, ctx.sampleRate);
      state.s2sWs.send(pcm16);
    };

    src.connect(proc);
    proc.connect(ctx.destination);
    state.s2sStream = stream;
    state.s2sAudioCtx = ctx;
    state.s2sProcessor = proc;
    state.s2sMicUnavailable = false;
    return true;
  }

  function releaseS2sMicGraph() {
    state.s2sMicToken += 1;
    state.s2sStreaming = false;
    setMicLevel(0);
    if (state.s2sProcessor) {
      state.s2sProcessor.onaudioprocess = null;
      state.s2sProcessor.disconnect();
      state.s2sProcessor = null;
    }
    if (state.s2sStream) {
      state.s2sStream.getTracks().forEach((t) => t.stop());
      state.s2sStream = null;
    }
    if (state.s2sAudioCtx) {
      state.s2sAudioCtx.close().catch(() => {});
      state.s2sAudioCtx = null;
    }
  }

  function pauseS2sMic(sendEnd = false) {
    state.s2sStreaming = false;
    setMicLevel(0);
    if (sendEnd && state.s2sWs && state.s2sWs.readyState === WebSocket.OPEN) {
      state.s2sWs.send(JSON.stringify({ type: "audio_end" }));
      state.s2sActiveUserIdx = null;
      setCallPhase("thinking", "Max is thinking…", "Waiting for Max's reply…");
    }
  }

  async function startS2sMicStream(userInitiated = false) {
    if (!state.s2sWs || state.s2sWs.readyState !== WebSocket.OPEN) return;
    hideCallNotice();
    if (userInitiated) {
      state.s2sMicMutedByUser = false;
      state.s2sAwaitingGreeting = false;
    }
    stopPlayback();
    state.s2sActiveAssistantIdx = null;
    state.s2sActiveUserIdx = null;
    state.s2sTurnUserSpeechFrames = 0;
    await ensurePlaybackCtx();
    try {
      const ok = await ensureS2sMicGraph();
      if (!ok || !state.s2sWs || state.s2sWs.readyState !== WebSocket.OPEN) return;
      state.s2sStreaming = true;
      if (userInitiated) sfx.micStart();
      setCallPhase("listening");
    } catch (err) {
      const isDenied = err && (err.name === "NotAllowedError" || err.name === "PermissionDeniedError");
      if (userInitiated) {
        sfx.retry();
        state.s2sMicUnavailable = true;
        setCallPhase("paused", "Microphone unavailable", "Allow mic access and tap Speak to try again.");
        showCallNotice(
          isDenied
            ? "Microphone access was blocked. Allow microphone permission to talk with Max."
            : "No microphone detected. Connect a microphone to talk with Max.",
          [],
          "warn"
        );
      } else {
        setCallPhase("paused", "Your turn", "Tap Speak to reply to Max");
      }
    }
  }

  function handleMaxFinishedSpeaking() {
    state.s2sActiveAssistantIdx = null;
    if (!state.s2sReady || !state.s2sWs || state.s2sWs.readyState !== WebSocket.OPEN) return;
    if (state.s2sMicUnavailable || state.s2sMicMutedByUser) {
      setCallPhase("paused", "Your turn", "Tap Speak to reply");
      return;
    }
    startS2sMicStream(false);
  }

  function playPcm24k(base64Data) {
    const bin = atob(base64Data);
    const evenLen = bin.length - (bin.length % 2);
    if (evenLen <= 0) return;
    const bytes = new Uint8Array(evenLen);
    for (let i = 0; i < evenLen; i++) bytes[i] = bin.charCodeAt(i);
    const int16 = new Int16Array(bytes.buffer);
    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768;

    if (!state.playbackCtx) {
      state.playbackCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 24000 });
      state.nextPlayTime = state.playbackCtx.currentTime;
    }
    const ctx = state.playbackCtx;
    if (ctx.state === "suspended") {
      ctx.resume().catch(() => {});
    }
    const buf = ctx.createBuffer(1, float32.length, 24000);
    buf.getChannelData(0).set(float32);
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    const startAt = Math.max(state.nextPlayTime, ctx.currentTime);
    src.onended = () => {
      state.playbackSources = state.playbackSources.filter((s) => s !== src);
      if (state.playbackSources.length === 0 && state.s2sTurnCompletePendingPlayback) {
        state.s2sTurnCompletePendingPlayback = false;
        handleMaxFinishedSpeaking();
      }
    };
    state.playbackSources.push(src);
    src.start(startAt);
    state.nextPlayTime = startAt + buf.duration;
  }

  function handlePrimaryCallAction() {
    if (state.s2sPhase === "disconnected" || state.s2sPhase === "error") {
      const shouldPreserve = state.s2sMessages.length > 0 || state.s2sTurns > 0 || state.s2sUserEngaged;
      if (state.currentLesson) openLiveCall(state.currentLesson, { reconnect: shouldPreserve });
      return;
    }
    if (!state.s2sReady) return;
    if (state.s2sPhase === "listening" && state.s2sStreaming) {
      sfx.micStop();
      state.s2sMicMutedByUser = false;
      pauseS2sMic(true);
    } else {
      startS2sMicStream(true);
    }
  }

  function closeS2s() {
    state.s2sIntentionalClose = true;
    releaseS2sMicGraph();
    closePlaybackCtx();
    if (state.s2sWs) {
      const ws = state.s2sWs;
      state.s2sWs = null;
      state.s2sReady = false;
      try {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "end" }));
        }
        ws.close();
      } catch {}
    }
  }

  function openLiveCall(lesson, options = {}) {
    const isReconnect = Boolean(options.reconnect);
    closeS2s();
    hideCallNotice();
    state.s2sIntentionalClose = false;
    state.s2sAwaitingGreeting = false;
    state.s2sTurnCompletePendingPlayback = false;
    state.s2sMicMutedByUser = false;
    state.s2sActiveAssistantIdx = null;
    state.s2sActiveUserIdx = null;
    if (!isReconnect) {
      state.s2sTurns = 0;
      state.s2sUserEngaged = false;
      state.s2sTurnUserSpeechFrames = 0;
      state.s2sMessages = [];
      state.s2sPendingSave = null;
      state.s2sMicUnavailable = false;
    }

    ensurePlaybackCtx().catch(() => {});
    showView("call");
    $("callScenario").textContent = lesson.title;
    $("callCaptions").classList.toggle("hidden", !state.showCaptions);
    $("captionToggleBtn").classList.toggle("active", state.showCaptions);
    $("captionToggleBtn").setAttribute("aria-pressed", String(state.showCaptions));
    renderCaptions();
    updateCallProgressUI();
    setCallPhase(
      "connecting",
      isReconnect ? "Reconnecting to Max…" : "Connecting to Max…",
      isReconnect ? "Picking up where you left off" : "You'll hear Max greet you in a moment"
    );

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const greetFlag = isReconnect ? "&greet=0" : "&greet=1";
    const ws = new WebSocket(
      `${proto}://${location.host}/ws/s2s?mode=roleplay&lesson_id=${encodeURIComponent(lesson.id)}${greetFlag}`
    );
    state.s2sWs = ws;

    ws.onmessage = (ev) => {
      if (state.s2sWs !== ws) return;
      let msg;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (msg.type === "ready") {
        state.s2sReady = true;
        sfx.callConnect();
        if (isReconnect) {
          setCallPhase("paused", "Reconnected · Your turn", "Tap Speak to keep chatting");
        } else {
          setCallPhase("thinking", "Max is getting ready…", "Wait a second for Max's greeting");
        }
      } else if (msg.type === "greeting_start") {
        state.s2sAwaitingGreeting = true;
        setCallPhase("thinking", "Max is greeting you…", "Listen up, then reply naturally");
      } else if (msg.type === "audio" && msg.data) {
        if (state.s2sStreaming) {
          pauseS2sMic(false);
          state.s2sActiveUserIdx = null;
        }
        setCallPhase("max-speaking");
        playPcm24k(msg.data);
      } else if (msg.type === "interrupted") {
        stopPlayback();
        state.s2sActiveAssistantIdx = null;
        if (!state.s2sStreaming) {
          setCallPhase("paused", "Your turn", "Tap Speak to continue");
        }
      } else if (msg.type === "transcript" && msg.text) {
        if (msg.role === "user") {
          state.s2sUserEngaged = true;
          state.s2sAwaitingGreeting = false;
          updateCallProgressUI();
          appendCaptionDelta("user", msg.text);
        } else if (msg.role === "assistant") {
          if (state.s2sStreaming) {
            pauseS2sMic(false);
            state.s2sActiveUserIdx = null;
          }
          appendCaptionDelta("assistant", msg.text);
        }
      } else if (msg.type === "turn_complete") {
        const isGreeting = Boolean(msg.is_greeting || state.s2sAwaitingGreeting);
        state.s2sAwaitingGreeting = false;
        if (!isGreeting) {
          state.s2sTurns += 1;
          state.scores.push(95);
          state.lessonXp += 10;
          updateCallProgressUI();
        }
        if (state.playbackSources.length > 0) {
          state.s2sTurnCompletePendingPlayback = true;
        } else {
          handleMaxFinishedSpeaking();
        }
      } else if (msg.type === "info" && msg.message) {
        $("callSubStatus").textContent = msg.message;
      } else if (msg.type === "error") {
        state.s2sReady = false;
        releaseS2sMicGraph();
        sfx.retry();
        setCallPhase("error", "Live Call couldn't connect", msg.message || "Try again in a moment.");
      }
    };

    ws.onerror = () => {
      if (state.s2sWs !== ws) return;
      state.s2sReady = false;
      sfx.retry();
      setCallPhase("error", "Connection failed", "Couldn't connect to Max right now. Please try again.");
    };

    ws.onclose = () => {
      if (state.s2sWs !== ws) return;
      state.s2sReady = false;
      state.s2sWs = null;
      releaseS2sMicGraph();
      if (!state.s2sIntentionalClose && state.s2sPhase !== "error") {
        setCallPhase("disconnected");
      }
    };
  }

  /* Event bindings */
  document.querySelectorAll(".theme-toggle").forEach((btn) => {
    btn.addEventListener("click", toggleTheme);
  });

  document.querySelectorAll(".sfx-toggle").forEach((btn) => {
    btn.addEventListener("click", () => sfx.toggle());
  });

  colorSchemeMedia.addEventListener("change", () => {
    if (!getStoredTheme()) {
      applyTheme(null);
    }
  });

  window.addEventListener("storage", (e) => {
    if (e.key === THEME_STORAGE_KEY) {
      applyTheme(getStoredTheme());
    } else if (e.key === SFX_STORAGE_KEY) {
      sfx.setMuted(e.newValue === "1");
    } else if (e.key === PROGRESS_STORAGE_KEY) {
      state.progress = progressStore.load();
      renderPath();
    }
  });

  $("resetProgressBtn").addEventListener("click", () => {
    const dlg = $("resetDialog");
    if (dlg && typeof dlg.showModal === "function") {
      dlg.showModal();
    }
  });

  $("resetCancelBtn").addEventListener("click", () => {
    $("resetDialog").close();
  });

  $("resetConfirmBtn").addEventListener("click", () => {
    state.progress = progressStore.reset();
    $("resetDialog").close();
    renderPath();
  });

  $("resetDialog").addEventListener("click", (e) => {
    if (e.target === $("resetDialog")) {
      $("resetDialog").close();
    }
  });

  $("startNextBtn").addEventListener("click", () => {
    const active = state.lessons.find((l) => l.id === state.activeLessonId) || state.lessons[0];
    if (active) openLesson(active);
  });

  $("closeLessonBtn").addEventListener("click", () => {
    sfx.tap();
    stopRecording(true);
    renderPath();
    showView("home");
  });

  $("closeCallBtn").addEventListener("click", () => {
    sfx.callEnd();
    closeS2s();
    hideCallNotice();
    renderPath();
    showView("home");
  });

  $("listenBtn").addEventListener("click", () => {
    if (!state.currentLesson) return;
    speakBrowser(state.currentLesson.exercises[state.exerciseIndex].target, 1.0);
  });

  $("slowBtn").addEventListener("click", () => {
    if (!state.currentLesson) return;
    speakBrowser(state.currentLesson.exercises[state.exerciseIndex].target, 0.72);
  });

  $("hintToggleBtn").addEventListener("click", () => {
    if (!state.currentLesson) return;
    sfx.tap();
    state.showHints = !state.showHints;
    renderHints(state.currentLesson.exercises[state.exerciseIndex]);
  });

  $("micBtn").addEventListener("click", () => listenOnce(submitDrill));

  $("explainBtn").addEventListener("click", () => {
    sfx.tap();
    requestExplain();
  });
  $("continueBtn").addEventListener("click", advanceAfterFeedback);

  $("callTalkBtn").addEventListener("click", handlePrimaryCallAction);
  $("callOrb").addEventListener("click", handlePrimaryCallAction);

  $("callEndBtn").addEventListener("click", finishLesson);
  $("captionToggleBtn").addEventListener("click", () => {
    sfx.tap();
    state.showCaptions = !state.showCaptions;
    $("callCaptions").classList.toggle("hidden", !state.showCaptions);
    $("captionToggleBtn").classList.toggle("active", state.showCaptions);
    $("captionToggleBtn").setAttribute("aria-pressed", String(state.showCaptions));
  });

  $("completeRetryBtn").addEventListener("click", async () => {
    if (!state.s2sPendingSave || state.s2sSaving) return;
    state.s2sSaving = true;
    const btn = $("completeRetryBtn");
    btn.disabled = true;
    btn.textContent = "Saving…";
    try {
      const data = await saveS2sCompletion(state.s2sPendingSave);
      sfx.complete();
      showCompleteView({
        title: "Lesson complete!",
        subtitle: `${data.lesson_title || "Lesson"} is now marked complete.`,
        acc: 95,
      });
    } catch (err) {
      sfx.retry();
      $("completeSubtitle").textContent = `${err && err.message ? err.message : "Still couldn't save."} Please try again in a moment.`;
    } finally {
      state.s2sSaving = false;
      btn.disabled = false;
      btn.textContent = "Retry Save";
    }
  });

  $("completeNextBtn").addEventListener("click", () => {
    sfx.tap();
    renderPath();
    showView("home");
  });

  window.addEventListener("pagehide", () => {
    stopRecording(true);
    closeS2s();
  });

  async function init() {
    applyTheme(getStoredTheme());
    sfx.syncUI();
    state.progress = progressStore.load();
    updateStats();
    try {
      const [currRes, stateRes] = await Promise.all([
        fetchWithTimeout("/api/curriculum"),
        fetchWithTimeout("/api/state"),
      ]);
      if (!currRes.ok || !stateRes.ok) {
        throw new Error("Couldn't load lessons right now.");
      }
      const curr = await parseJsonResponse(currRes);
      const st = await parseJsonResponse(stateRes);

      state.units = curr.units || [];
      state.lessons = flattenLessons(state.units);

      renderPath();
      showView("home");
      showHomeNotice(st.llm_ready === false ? (st.llm_error || "Speaking practice is temporarily unavailable.") : "");
    } catch (err) {
      showView("home");
      showHomeNotice(formatFetchError(err, "Couldn't load LinguaSpeak right now. Please try again."));
    }
  }

  init();
})();
