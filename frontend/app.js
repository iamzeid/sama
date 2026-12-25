(() => {
  "use strict";

  const state = {
    lessons: [],
    progress: {},
    activeLessonId: null,
    currentLesson: null,
    exerciseIndex: 0,
    scores: [],
    lessonXp: 0,
    lastTranscript: "",
    recording: false,
    recognition: null,
    audioCtx: null,
    analyser: null,
    stream: null,
    rafId: null,
    s2sWs: null,
    s2sReady: false,
    s2sStreaming: false,
    s2sStream: null,
    s2sAudioCtx: null,
    s2sProcessor: null,
    showCaptions: true,
    playbackCtx: null,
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

    $("lessonProgressFill").style.width = `${pct}%`;
    $("cardPrompt").textContent = ex.prompt || "Say this aloud";
    $("cardPhrase").textContent = ex.target || "";
    $("micStatus").textContent = SpeechRecognition ? "Tap to speak" : "Type what you said";
    $("typeFallback").classList.toggle("hidden", Boolean(SpeechRecognition));
    $("manualInput").value = "";
    $("feedbackSheet").classList.add("hidden");
    $("explainBox").classList.add("hidden");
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
    if (!text) return;
    state.lastTranscript = text;
    const ex = state.currentLesson.exercises[state.exerciseIndex];

    $("micStatus").textContent = "Checking…";
    try {
      const res = await fetch("/api/turn", {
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
      const data = await res.json();
      $("micStatus").textContent = "";
      if (!res.ok) {
        showError(data.detail || "Could not evaluate your answer.");
        return;
      }
      showFeedback(data);
    } catch {
      $("micStatus").textContent = "";
      showError("Could not reach the backend server.");
    }
  }

  async function requestExplain() {
    const ex = state.currentLesson.exercises[state.exerciseIndex];
    const btn = $("explainBtn");
    btn.disabled = true;
    try {
      const res = await fetch("/api/turn", {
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
      const data = await res.json();
      $("explainBox").textContent = res.ok ? (data.final_response || "") : (data.detail || "Explain failed.");
      $("explainBox").classList.remove("hidden");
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

  function finishLesson() {
    stopRecording();
    closeS2s();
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
    const bars = Array.from($("waveform").querySelectorAll("span"));
    $("waveform").classList.add("active");
    try {
      state.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      state.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const src = state.audioCtx.createMediaStreamSource(state.stream);
      state.analyser = state.audioCtx.createAnalyser();
      state.analyser.fftSize = 64;
      src.connect(state.analyser);
      const buf = new Uint8Array(state.analyser.frequencyBinCount);

      const draw = () => {
        if (!state.recording || !state.analyser) return;
        state.analyser.getByteFrequencyData(buf);
        bars.forEach((b, i) => {
          b.style.height = `${7 + Math.round(((buf[i % buf.length] || 0) / 255) * 20)}px`;
        });
        state.rafId = requestAnimationFrame(draw);
      };
      draw();
    } catch {
      bars.forEach((b, i) => {
        b.style.height = `${10 + (i % 3) * 5}px`;
      });
    }
  }

  function stopWaveform() {
    $("waveform").classList.remove("active");
    if (state.rafId) cancelAnimationFrame(state.rafId);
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

  function stopRecording() {
    if (state.recognition) {
      try { state.recognition.stop(); } catch {}
      state.recognition = null;
    }
    state.recording = false;
    $("micBtn").classList.remove("recording");
    $("micIcon").textContent = "🎤";
    stopWaveform();
  }

  function listenOnce(onDone) {
    if (!SpeechRecognition) {
      $("typeFallback").classList.remove("hidden");
      return;
    }
    if (state.recording) {
      stopRecording();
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
    rec.onresult = (e) => {
      captured = (e.results[0] && e.results[0][0].transcript) || "";
    };
    rec.onend = () => {
      stopRecording();
      if (captured) onDone(captured);
      else $("micStatus").textContent = "Tap to speak";
    };
    rec.onerror = () => {
      stopRecording();
      $("typeFallback").classList.remove("hidden");
      $("micStatus").textContent = "Tap to speak";
    };
    rec.start();
  }

  /* Native 16kHz PCM16 Speech-to-Speech Streaming (Gemini Live) */
  function downsampleTo16kInt16(float32Buffer, inputRate) {
    const targetRate = 16000;
    const ratio = inputRate / targetRate;
    const outLen = Math.floor(float32Buffer.length / ratio);
    const out = new Int16Array(outLen);
    for (let i = 0; i < outLen; i++) {
      const sample = Math.max(-1, Math.min(1, float32Buffer[Math.floor(i * ratio)] || 0));
      out[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
    }
    return out.buffer;
  }

  async function startS2sMicStream() {
    if (!state.s2sWs || state.s2sWs.readyState !== WebSocket.OPEN) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const src = ctx.createMediaStreamSource(stream);
      const proc = ctx.createScriptProcessor(4096, 1, 1);

      proc.onaudioprocess = (ev) => {
        if (!state.s2sStreaming || !state.s2sWs || state.s2sWs.readyState !== WebSocket.OPEN) return;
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
      $("callOrb").classList.add("speaking");
      $("callTalkBtn").textContent = "Done Speaking";
      $("callStatus").textContent = "Listening live…";
    } catch {
      $("callStatus").textContent = "Microphone access denied.";
    }
  }

  function stopS2sMicStream(sendEnd = false) {
    state.s2sStreaming = false;
    if (sendEnd && state.s2sWs && state.s2sWs.readyState === WebSocket.OPEN) {
      state.s2sWs.send(JSON.stringify({ type: "audio_end" }));
      $("callStatus").textContent = "Listening to reply…";
    }
    if (state.s2sProcessor) {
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
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const int16 = new Int16Array(bytes.buffer);
    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768;

    if (!state.playbackCtx) {
      state.playbackCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 24000 });
      state.nextPlayTime = state.playbackCtx.currentTime;
    }
    const buf = state.playbackCtx.createBuffer(1, float32.length, 24000);
    buf.getChannelData(0).set(float32);
    const src = state.playbackCtx.createBufferSource();
    src.buffer = buf;
    src.connect(state.playbackCtx.destination);
    const startAt = Math.max(state.nextPlayTime, state.playbackCtx.currentTime);
    src.start(startAt);
    state.nextPlayTime = startAt + buf.duration;
  }

  function closeS2s() {
    stopS2sMicStream(false);
    if (state.s2sWs) {
      try { state.s2sWs.close(); } catch {}
      state.s2sWs = null;
      state.s2sReady = false;
    }
  }

  function openLiveCall(lesson) {
    showView("call");
    $("callScenario").textContent = lesson.title;
    $("callStatus").textContent = "Connecting…";
    $("callTalkBtn").disabled = true;
    const cap = $("callCaptions");
    cap.textContent = lesson.starter || "";
    cap.classList.toggle("hidden", !state.showCaptions);

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/s2s?mode=roleplay&lesson_id=${encodeURIComponent(lesson.id)}`);
    state.s2sWs = ws;

    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.type === "ready") {
        state.s2sReady = true;
        $("callTalkBtn").disabled = false;
        $("callStatus").textContent = "Connected · Tap Speak";
      } else if (msg.type === "audio" && msg.data) {
        $("callOrb").classList.add("speaking");
        $("callStatus").textContent = "Speaking…";
        playPcm24k(msg.data);
      } else if (msg.type === "transcript" && msg.role === "assistant") {
        cap.textContent = msg.text;
      } else if (msg.type === "turn_complete") {
        $("callOrb").classList.remove("speaking");
        $("callStatus").textContent = "Tap Speak to reply";
        state.scores.push(95);
        state.lessonXp += 10;
      } else if (msg.type === "error") {
        state.s2sReady = false;
        $("callTalkBtn").disabled = true;
        $("callStatus").textContent = msg.message || "Live Call failed to connect.";
      }
    };

    ws.onerror = () => {
      $("callTalkBtn").disabled = true;
      $("callStatus").textContent = "WebSocket connection failed.";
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
    stopRecording();
    renderPath();
    showView("home");
  });

  $("closeCallBtn").addEventListener("click", () => {
    closeS2s();
    renderPath();
    showView("home");
  });

  $("listenBtn").addEventListener("click", () => {
    speakBrowser(state.currentLesson.exercises[state.exerciseIndex].target, 1.0);
  });

  $("slowBtn").addEventListener("click", () => {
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

  async function init() {
    const [currRes, stateRes] = await Promise.all([
      fetch("/api/curriculum"),
      fetch("/api/state"),
    ]);
    const curr = await currRes.json();
    const st = await stateRes.json();

    state.lessons = flattenLessons(curr.units);
    state.progress = st.progress || {};

    updateStats();
    renderPath();
    showView("home");
  }

  init();
})();
