(() => {
  "use strict";

  const REQUEST_TIMEOUT_MS = 30000;

  const state = {
    lessons: [],
    progress: {},
    activeLessonId: null,
    currentLesson: null,
    exerciseIndex: 0,
    scores: [],
    lessonXp: 0,
    lastTranscript: "",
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
    assistantCaption: "",
    userCaption: "",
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

  function updateStats() {
    const p = state.progress || {};
    $("homeStreak").textContent = p.streak ?? 1;
    $("homeXp").textContent = p.xp ?? 0;
    $("homeHearts").textContent = p.hearts ?? 5;
    $("lessonHearts").textContent = p.hearts ?? 5;
    $("completeStreak").textContent = p.streak ?? 1;
  }

  function flattenLessons(units) {
    const out = [];
    for (const unit of units || []) {
      for (const lesson of unit.lessons || []) {
        out.push({ ...lesson, unit_title: unit.title });
      }
    }
    return out;
  }

  function renderPath() {
    const completed = new Set(state.progress.completed_lessons || []);
    const list = $("pathList");
    list.innerHTML = "";

    let foundActive = false;
    for (const lesson of state.lessons) {
      const wrap = document.createElement("div");
      wrap.className = "node-wrap";

      const isDone = completed.has(lesson.id);
      let status = "locked";
      if (isDone) {
        status = "done";
      } else if (!foundActive) {
        status = "active";
        foundActive = true;
        state.activeLessonId = lesson.id;
      }

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `path-node ${status}`;
      if (lesson.mode === "roleplay") btn.classList.add("max");
      btn.disabled = status === "locked";
      btn.textContent = isDone ? "✓" : status === "locked" ? "🔒" : lesson.icon || "🎯";
      btn.addEventListener("click", () => {
        if (status !== "locked") openLesson(lesson);
      });

      const label = document.createElement("span");
      label.className = "node-label";
      label.textContent = lesson.mode === "roleplay" ? `${lesson.title} · MAX` : lesson.title;

      wrap.appendChild(btn);
      wrap.appendChild(label);
      list.appendChild(wrap);
    }

    if (!foundActive && state.lessons.length) {
      state.activeLessonId = state.lessons[0].id;
    }

    const active = state.lessons.find((l) => l.id === state.activeLessonId) || state.lessons[0];
    $("startNextBtn").textContent = active && active.mode === "roleplay" ? "Start Live Call" : "Continue";
  }

  function showHomeNotice(message) {
    let banner = $("homeNotice");
    if (!banner) {
      banner = document.createElement("p");
      banner.id = "homeNotice";
      banner.style.cssText =
        "max-width:560px;margin:0 auto 12px;padding:10px 14px;border-radius:12px;" +
        "background:rgba(127,29,29,0.9);border:1px solid #ff4b4b;color:#fff;font-size:0.9rem;text-align:center;";
      const pathWrap = document.querySelector(".path-wrap");
      if (pathWrap && pathWrap.parentNode) {
        pathWrap.parentNode.insertBefore(banner, pathWrap);
      }
    }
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

  function renderCard() {
    const lesson = state.currentLesson;
    const exercises = lesson.exercises || [];
    const ex = exercises[state.exerciseIndex];
    const pct = Math.round((state.exerciseIndex / Math.max(exercises.length, 1)) * 100);

    state.lastTranscript = "";
    state.submitting = false;
    $("manualSendBtn").disabled = false;
    $("micBtn").disabled = false;
    $("lessonProgressFill").style.width = `${pct}%`;
    $("cardPrompt").textContent = ex.prompt || "Say this aloud";
    $("cardPhrase").textContent = ex.target || "";
    $("micStatus").textContent = SpeechRecognition ? "Tap to speak" : "Type what you said";
    $("typeFallback").classList.toggle("hidden", Boolean(SpeechRecognition));
    $("manualInput").value = "";
    $("feedbackSheet").classList.add("hidden");
    $("explainBox").classList.add("hidden");
    $("explainBox").textContent = "";
  }

  function showFeedback(data) {
    const report = data.pronunciation_report || { accuracy_score: 0, coaching_tip: "" };
    const score = report.accuracy_score ?? 0;
    state.scores.push(score);
    state.lessonXp += data.last_xp_gained || 0;
    state.progress = data.progress || state.progress;
    updateStats();

    const sheet = $("feedbackSheet");
    sheet.classList.remove("hidden", "good", "almost", "retry");

    if (score >= 85) {
      sheet.classList.add("good");
      $("sheetTitle").textContent = "Nice!";
      $("explainBtn").classList.add("hidden");
    } else if (score >= 60) {
      sheet.classList.add("almost");
      $("sheetTitle").textContent = "Almost!";
      $("explainBtn").classList.remove("hidden");
    } else {
      sheet.classList.add("retry");
      $("sheetTitle").textContent = "Try again";
      $("explainBtn").classList.remove("hidden");
    }

    $("sheetMessage").textContent = report.coaching_tip || "";
    $("explainBox").classList.add("hidden");
  }

  function showError(message) {
    const sheet = $("feedbackSheet");
    sheet.classList.remove("hidden", "good", "almost");
    sheet.classList.add("retry");
    $("sheetTitle").textContent = "Error";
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

    $("manualSendBtn").disabled = true;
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
        }),
      });
      const data = await parseJsonResponse(res);
      $("micStatus").textContent = "";
      if (!res.ok) {
        showError(data.detail || "Could not evaluate your answer.");
        return;
      }
      showFeedback(data);
    } catch (err) {
      $("micStatus").textContent = "";
      showError(formatFetchError(err, "Could not reach the backend server."));
    } finally {
      state.submitting = false;
      $("manualSendBtn").disabled = false;
      $("micBtn").disabled = false;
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
        }),
      });
      const data = await parseJsonResponse(res);
      $("explainBox").textContent = res.ok
        ? (data.final_response || "No extra explanation available.")
        : (data.detail || "Explain failed.");
    } catch (err) {
      $("explainBox").textContent = formatFetchError(err, "Could not reach the backend server.");
    } finally {
      btn.disabled = false;
    }
  }

  function advanceAfterFeedback() {
    const total = state.currentLesson.exercises.length;
    if (state.exerciseIndex + 1 < total) {
      state.exerciseIndex += 1;
      renderCard();
    } else {
      finishLesson();
    }
  }

  async function finishLesson() {
    const wasRoleplay = state.currentLesson && state.currentLesson.mode === "roleplay";
    const completedTurns = state.s2sTurns;
    const lessonId = state.currentLesson ? state.currentLesson.id : null;

    stopRecording();
    closeS2s();

    if (wasRoleplay && lessonId && completedTurns > 0) {
      try {
        const res = await fetchWithTimeout("/api/s2s/complete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ lesson_id: lessonId, turns: completedTurns }),
        });
        const data = await parseJsonResponse(res);
        if (res.ok && data.progress) {
          state.progress = data.progress;
          state.lessonXp = data.last_xp_gained || state.lessonXp;
          updateStats();
        }
      } catch {
        // Keep completion screen responsive even if saving XP fails transiently.
      }
    }

    const avg = state.scores.length
      ? Math.round(state.scores.reduce((a, b) => a + b, 0) / state.scores.length)
      : 0;
    $("lessonProgressFill").style.width = "100%";
    $("completeXp").textContent = `+${state.lessonXp}`;
    $("completeAcc").textContent = `${avg}%`;
    $("completeStreak").textContent = state.progress.streak ?? 1;
    showView("complete");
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
      $("typeFallback").classList.remove("hidden");
      return;
    }
    if (state.recording) {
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
      $("typeFallback").classList.remove("hidden");
      const code = (e && e.error) || "";
      if (code === "not-allowed" || code === "service-not-allowed") {
        $("micStatus").textContent = "Microphone blocked. Allow access or type below.";
      } else if (code === "no-speech") {
        $("micStatus").textContent = "No speech detected. Try again or type below.";
      } else if (code === "network") {
        $("micStatus").textContent = "Speech recognition network error. Type below instead.";
      } else {
        $("micStatus").textContent = "Voice capture unavailable. Type below instead.";
      }
    };
    try {
      rec.start();
    } catch {
      stopRecording(true);
      $("typeFallback").classList.remove("hidden");
      $("micStatus").textContent = "Could not start microphone. Type below instead.";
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

  function renderCaptions(fallback = "") {
    const cap = $("callCaptions");
    const lines = [];
    if (state.userCaption) lines.push(`You: ${state.userCaption}`);
    if (state.assistantCaption) lines.push(`Max: ${state.assistantCaption}`);
    cap.textContent = lines.length ? lines.join("\n") : fallback;
  }

  function stopPlayback() {
    for (const src of state.playbackSources) {
      try { src.stop(); } catch {}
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

  async function startS2sMicStream() {
    if (!state.s2sWs || state.s2sWs.readyState !== WebSocket.OPEN) return;
    const token = ++state.s2sMicToken;
    stopPlayback();
    await ensurePlaybackCtx();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (
        token !== state.s2sMicToken ||
        !state.s2sWs ||
        state.s2sWs.readyState !== WebSocket.OPEN
      ) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state === "suspended") {
        await ctx.resume().catch(() => {});
      }
      const src = ctx.createMediaStreamSource(stream);
      const proc = ctx.createScriptProcessor(4096, 1, 1);

      proc.onaudioprocess = (ev) => {
        if (!state.s2sStreaming || !state.s2sWs || state.s2sWs.readyState !== WebSocket.OPEN) return;
        if (state.s2sWs.bufferedAmount > 256 * 1024) return;
        const input = ev.inputBuffer.getChannelData(0);
        const pcm16 = downsampleTo16kInt16(input, ctx.sampleRate);
        state.s2sWs.send(pcm16);
      };

      src.connect(proc);
      proc.connect(ctx.destination);
      state.s2sStream = stream;
      state.s2sAudioCtx = ctx;
      state.s2sProcessor = proc;
      state.s2sStreaming = true;
      state.userCaption = "";
      state.assistantCaption = "";
      $("callOrb").classList.add("speaking");
      $("callTalkBtn").textContent = "Done Speaking";
      $("callStatus").textContent = "Listening live…";
    } catch {
      if (token === state.s2sMicToken) {
        $("callStatus").textContent = "Microphone access denied.";
      }
    }
  }

  function stopS2sMicStream(sendEnd = false) {
    state.s2sMicToken += 1;
    state.s2sStreaming = false;
    if (sendEnd && state.s2sWs && state.s2sWs.readyState === WebSocket.OPEN) {
      state.s2sWs.send(JSON.stringify({ type: "audio_end" }));
      $("callStatus").textContent = "Listening to reply…";
    }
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
    $("callTalkBtn").textContent = "Speak";
    $("callOrb").classList.remove("speaking");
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
    };
    state.playbackSources.push(src);
    src.start(startAt);
    state.nextPlayTime = startAt + buf.duration;
  }

  function closeS2s() {
    state.s2sIntentionalClose = true;
    stopS2sMicStream(false);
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

  function openLiveCall(lesson) {
    closeS2s();
    state.s2sIntentionalClose = false;
    state.s2sTurns = 0;
    state.assistantCaption = "";
    state.userCaption = "";

    showView("call");
    $("callScenario").textContent = lesson.title;
    $("callStatus").textContent = "Connecting…";
    $("callTalkBtn").disabled = true;
    const cap = $("callCaptions");
    cap.style.whiteSpace = "pre-line";
    cap.textContent = lesson.starter || "";
    cap.classList.toggle("hidden", !state.showCaptions);

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/s2s?mode=roleplay&lesson_id=${encodeURIComponent(lesson.id)}`);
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
        $("callTalkBtn").disabled = false;
        $("callStatus").textContent = "Connected · Tap Speak";
      } else if (msg.type === "audio" && msg.data) {
        $("callOrb").classList.add("speaking");
        $("callStatus").textContent = "Speaking…";
        playPcm24k(msg.data);
      } else if (msg.type === "interrupted") {
        stopPlayback();
        $("callOrb").classList.remove("speaking");
      } else if (msg.type === "transcript" && msg.text) {
        if (msg.role === "assistant") {
          state.assistantCaption += msg.text;
        } else if (msg.role === "user") {
          state.userCaption += msg.text;
        }
        renderCaptions(lesson.starter || "");
      } else if (msg.type === "turn_complete") {
        $("callOrb").classList.remove("speaking");
        $("callStatus").textContent = "Tap Speak to reply";
        state.s2sTurns += 1;
        state.scores.push(95);
        state.lessonXp += 10;
      } else if (msg.type === "info" && msg.message) {
        $("callStatus").textContent = msg.message;
      } else if (msg.type === "error") {
        state.s2sReady = false;
        stopS2sMicStream(false);
        $("callTalkBtn").disabled = true;
        $("callStatus").textContent = msg.message || "Live Call failed to connect.";
      }
    };

    ws.onerror = () => {
      if (state.s2sWs !== ws) return;
      state.s2sReady = false;
      $("callTalkBtn").disabled = true;
      $("callStatus").textContent = "WebSocket connection failed.";
    };

    ws.onclose = () => {
      if (state.s2sWs !== ws) return;
      state.s2sReady = false;
      state.s2sWs = null;
      stopS2sMicStream(false);
      $("callTalkBtn").disabled = true;
      if (!state.s2sIntentionalClose) {
        const current = $("callStatus").textContent || "";
        if (!/failed|error|not set|authentication/i.test(current)) {
          $("callStatus").textContent = "Call disconnected. Exit and reopen to reconnect.";
        }
      }
    };
  }

  /* Events */
  $("themeBtn").addEventListener("click", () => {
    const root = document.documentElement;
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    $("themeBtn").textContent = next === "dark" ? "☀️" : "🌙";
  });

  $("startNextBtn").addEventListener("click", () => {
    const active = state.lessons.find((l) => l.id === state.activeLessonId) || state.lessons[0];
    if (active) openLesson(active);
  });

  $("closeLessonBtn").addEventListener("click", () => {
    stopRecording(true);
    renderPath();
    showView("home");
  });

  $("closeCallBtn").addEventListener("click", () => {
    closeS2s();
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

  $("micBtn").addEventListener("click", () => listenOnce(submitDrill));
  $("manualSendBtn").addEventListener("click", () => submitDrill($("manualInput").value));
  $("manualInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") submitDrill($("manualInput").value);
  });

  $("explainBtn").addEventListener("click", requestExplain);
  $("continueBtn").addEventListener("click", advanceAfterFeedback);

  $("callTalkBtn").addEventListener("click", () => {
    if (!state.s2sReady) return;
    if (state.s2sStreaming) stopS2sMicStream(true);
    else startS2sMicStream();
  });

  $("callEndBtn").addEventListener("click", finishLesson);
  $("captionToggleBtn").addEventListener("click", () => {
    state.showCaptions = !state.showCaptions;
    $("callCaptions").classList.toggle("hidden", !state.showCaptions);
  });

  $("completeNextBtn").addEventListener("click", () => {
    renderPath();
    showView("home");
  });

  window.addEventListener("pagehide", () => {
    stopRecording(true);
    closeS2s();
  });

  async function init() {
    try {
      const [currRes, stateRes] = await Promise.all([
        fetchWithTimeout("/api/curriculum"),
        fetchWithTimeout("/api/state"),
      ]);
      if (!currRes.ok || !stateRes.ok) {
        throw new Error("Server returned an error while loading lessons.");
      }
      const curr = await parseJsonResponse(currRes);
      const st = await parseJsonResponse(stateRes);

      state.lessons = flattenLessons(curr.units);
      state.progress = st.progress || {};

      updateStats();
      renderPath();
      showView("home");
      showHomeNotice(st.llm_ready === false ? (st.llm_error || "LLM provider is not configured.") : "");
    } catch (err) {
      showView("home");
      showHomeNotice(formatFetchError(err, "Could not load LinguaSpeak from the backend server."));
    }
  }

  init();
})();
