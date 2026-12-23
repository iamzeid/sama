(() => {
  const USER_STORAGE_KEY = "sama_user_id";
  const MODEL_STORAGE_KEY = "sama_selected_model";

  const state = {
    userId: getOrCreateUserId(),
    tracks: [],
    flatDrills: [],
    activeDrillId: null,
    progress: null,
    defaultModel: "gemini-helium",
    mediaRecorder: null,
    audioChunks: [],
    isRecording: false,
    audioContext: null,
    analyser: null,
    animationId: null,
    stream: null,
  };

  const els = {
    modelSelect: document.getElementById("model-select"),
    refreshModelsBtn: document.getElementById("refresh-models-btn"),
    modelWarning: document.getElementById("model-warning"),
    hudStreak: document.getElementById("hud-streak"),
    hudXp: document.getElementById("hud-xp"),
    hudHearts: document.getElementById("hud-hearts"),
    hudLevel: document.getElementById("hud-level"),
    xpBarFill: document.getElementById("xp-bar-fill"),
    xpNextLabel: document.getElementById("xp-next-label"),
    tracksContainer: document.getElementById("tracks-container"),
    weakPhonemes: document.getElementById("weak-phonemes"),
    refillHeartsBtn: document.getElementById("refill-hearts-btn"),
    drillUnitBadge: document.getElementById("drill-unit-badge"),
    drillLevelBadge: document.getElementById("drill-level-badge"),
    drillMasteredBadge: document.getElementById("drill-mastered-badge"),
    drillTitle: document.getElementById("drill-title"),
    drillTarget: document.getElementById("drill-target"),
    drillStress: document.getElementById("drill-stress"),
    drillIpa: document.getElementById("drill-ipa"),
    drillTipBox: document.getElementById("drill-tip-box"),
    listenNormalBtn: document.getElementById("listen-normal-btn"),
    listenSlowBtn: document.getElementById("listen-slow-btn"),
    tipToggleBtn: document.getElementById("tip-toggle-btn"),
    waveform: document.getElementById("waveform"),
    recordBtn: document.getElementById("record-btn"),
    recordBtnLabel: document.getElementById("record-btn-label"),
    recordStatus: document.getElementById("record-status"),
    previewAudio: document.getElementById("preview-audio"),
    transcriptInput: document.getElementById("transcript-input"),
    submitTextBtn: document.getElementById("submit-text-btn"),
    feedbackCard: document.getElementById("feedback-card"),
    feedbackModel: document.getElementById("feedback-model"),
    feedbackXpBadge: document.getElementById("feedback-xp-badge"),
    scoreAccuracy: document.getElementById("score-accuracy"),
    scoreFluency: document.getElementById("score-fluency"),
    scoreProsody: document.getElementById("score-prosody"),
    feedbackHeard: document.getElementById("feedback-heard"),
    feedbackStrengths: document.getElementById("feedback-strengths"),
    feedbackTip: document.getElementById("feedback-tip"),
    feedbackNext: document.getElementById("feedback-next"),
    feedbackPhonemes: document.getElementById("feedback-phonemes"),
    retryDrillBtn: document.getElementById("retry-drill-btn"),
    nextDrillBtn: document.getElementById("next-drill-btn"),
    chatLog: document.getElementById("chat-log"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
  };

  function getOrCreateUserId() {
    let id = localStorage.getItem(USER_STORAGE_KEY);
    if (!id) {
      id = `learner-${Math.random().toString(36).slice(2, 10)}`;
      localStorage.setItem(USER_STORAGE_KEY, id);
    }
    return id;
  }

  function getSelectedModel() {
    return els.modelSelect.value || state.defaultModel;
  }

  async function loadModels(forceRefresh = false) {
    els.refreshModelsBtn.disabled = true;
    try {
      const res = await fetch(`/api/models?refresh=${forceRefresh ? "true" : "false"}`);
      const data = await res.json();
      state.defaultModel = data.default_model || "gemini-helium";
      const savedModel = localStorage.getItem(MODEL_STORAGE_KEY);

      els.modelSelect.innerHTML = "";
      (data.models || []).forEach((model) => {
        const opt = document.createElement("option");
        opt.value = model.id;
        opt.textContent = model.is_default
          ? `${model.id} (Default)`
          : `${model.id}`;
        if (model.description) opt.title = model.description;
        els.modelSelect.appendChild(opt);
      });

      const availableIds = new Set((data.models || []).map((m) => m.id));
      if (savedModel && availableIds.has(savedModel)) {
        els.modelSelect.value = savedModel;
      } else {
        els.modelSelect.value = state.defaultModel;
      }

      if (data.warning) {
        els.modelWarning.textContent = data.warning;
        els.modelWarning.classList.remove("hidden");
      } else {
        els.modelWarning.classList.add("hidden");
      }
    } catch (_err) {
      els.modelWarning.textContent = "Could not load models from backend.";
      els.modelWarning.classList.remove("hidden");
    } finally {
      els.refreshModelsBtn.disabled = false;
    }
  }

  async function loadCurriculum() {
    const res = await fetch("/api/curriculum");
    const data = await res.json();
    state.tracks = data.tracks || [];
    state.flatDrills = state.tracks.flatMap((track) =>
      track.drills.map((drill) => ({
        ...drill,
        trackId: track.id,
        trackTitle: track.title,
        unitBadge: track.badge,
        color: track.color,
      }))
    );
    if (!state.activeDrillId && state.flatDrills.length > 0) {
      state.activeDrillId = state.flatDrills[0].id;
    }
    renderTracks();
    renderActiveDrill();
  }

  async function loadProgress() {
    const res = await fetch(`/api/progress/${encodeURIComponent(state.userId)}`);
    state.progress = await res.json();
    renderProgress();
    renderTracks();
    renderActiveDrill();
  }

  function renderProgress() {
    if (!state.progress) return;
    const p = state.progress;
    els.hudStreak.textContent = String(p.streak);
    els.hudXp.textContent = `${p.xp} XP`;
    els.hudHearts.textContent = `${p.hearts}/${p.max_hearts}`;
    els.hudLevel.textContent = `Level ${p.level}`;

    const pct = Math.min(100, Math.round(((100 - p.xp_to_next_level) / 100) * 100));
    els.xpBarFill.style.width = `${pct}%`;
    els.xpNextLabel.textContent = `${p.xp_to_next_level} XP to Level ${p.level + 1}`;

    if (p.hearts < p.max_hearts) {
      els.refillHeartsBtn.classList.remove("hidden");
    } else {
      els.refillHeartsBtn.classList.add("hidden");
    }

    els.weakPhonemes.innerHTML = "";
    if (!p.weak_phonemes || p.weak_phonemes.length === 0) {
      const span = document.createElement("span");
      span.className = "muted small";
      span.textContent = "Complete a speaking drill to spot tricky sounds.";
      els.weakPhonemes.appendChild(span);
    } else {
      p.weak_phonemes.forEach((item) => {
        const chip = document.createElement("span");
        chip.className = "chip red";
        chip.textContent = `${item.phoneme} (${item.count}x)`;
        els.weakPhonemes.appendChild(chip);
      });
    }
  }

  function renderTracks() {
    const mastered = new Set(state.progress?.mastered_drills || []);
    els.tracksContainer.innerHTML = "";

    state.tracks.forEach((track) => {
      const group = document.createElement("div");
      group.className = "track-group";

      const heading = document.createElement("div");
      heading.className = "track-title";
      const dot = document.createElement("span");
      dot.className = "track-dot";
      dot.style.background = track.color;
      heading.appendChild(dot);
      heading.appendChild(document.createTextNode(`${track.badge}: ${track.title}`));
      group.appendChild(heading);

      track.drills.forEach((drill) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "drill-item";
        if (drill.id === state.activeDrillId) btn.classList.add("active");

        const titleSpan = document.createElement("span");
        titleSpan.className = "drill-item-title";
        titleSpan.textContent = drill.title;

        const statusSpan = document.createElement("span");
        statusSpan.className = "drill-item-status";
        statusSpan.textContent = mastered.has(drill.id) ? "✅" : "🎙️";

        btn.appendChild(titleSpan);
        btn.appendChild(statusSpan);
        btn.addEventListener("click", () => {
          state.activeDrillId = drill.id;
          els.feedbackCard.classList.add("hidden");
          els.previewAudio.classList.add("hidden");
          els.drillTipBox.classList.add("hidden");
          renderTracks();
          renderActiveDrill();
        });
        group.appendChild(btn);
      });

      els.tracksContainer.appendChild(group);
    });
  }

  function getActiveDrill() {
    return state.flatDrills.find((d) => d.id === state.activeDrillId) || null;
  }

  function renderActiveDrill() {
    const drill = getActiveDrill();
    if (!drill) return;
    const mastered = new Set(state.progress?.mastered_drills || []);

    els.drillUnitBadge.textContent = drill.unitBadge;
    els.drillLevelBadge.textContent = drill.level;
    els.drillMasteredBadge.classList.toggle("hidden", !mastered.has(drill.id));
    els.drillTitle.textContent = drill.title;
    els.drillTarget.textContent = drill.target_text;
    els.drillStress.textContent = `Stress: ${drill.stress_guide}`;
    els.drillIpa.textContent = drill.ipa;
    els.drillTipBox.textContent = drill.tip;
  }

  function speakTarget(rate = 1.0) {
    const drill = getActiveDrill();
    if (!drill || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(drill.target_text);
    utter.lang = "en-US";
    utter.rate = rate;
    window.speechSynthesis.speak(utter);
  }

  function drawIdleWaveform() {
    const ctx = els.waveform.getContext("2d");
    const { width, height } = els.waveform;
    ctx.clearRect(0, 0, width, height);
    ctx.strokeStyle = "rgba(158, 176, 196, 0.35)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, height / 2);
    ctx.lineTo(width, height / 2);
    ctx.stroke();
  }

  function drawLiveWaveform() {
    if (!state.analyser || !state.isRecording) return;
    const ctx = els.waveform.getContext("2d");
    const { width, height } = els.waveform;
    const buffer = new Uint8Array(state.analyser.fftSize);
    state.analyser.getByteTimeDomainData(buffer);

    ctx.clearRect(0, 0, width, height);
    ctx.strokeStyle = "#1cb0f6";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    const slice = width / buffer.length;
    let x = 0;
    for (let i = 0; i < buffer.length; i += 1) {
      const v = buffer[i] / 128.0;
      const y = (v * height) / 2;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
      x += slice;
    }
    ctx.stroke();
    state.animationId = requestAnimationFrame(drawLiveWaveform);
  }

  async function toggleRecording() {
    if (state.isRecording) {
      stopRecording();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      state.stream = stream;
      state.audioChunks = [];
      state.mediaRecorder = new MediaRecorder(stream);

      state.audioContext = new (window.AudioContext || window.webkitAudioContext)();
      const source = state.audioContext.createMediaStreamSource(stream);
      state.analyser = state.audioContext.createAnalyser();
      state.analyser.fftSize = 256;
      source.connect(state.analyser);

      state.mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) state.audioChunks.push(event.data);
      };

      state.mediaRecorder.onstop = async () => {
        const mime = state.mediaRecorder?.mimeType || "audio/webm";
        const blob = new Blob(state.audioChunks, { type: mime });
        els.previewAudio.src = URL.createObjectURL(blob);
        els.previewAudio.classList.remove("hidden");
        await submitEvaluation({ audioBlob: blob, transcript: "" });
      };

      state.mediaRecorder.start();
      state.isRecording = true;
      els.recordBtn.classList.add("recording");
      els.recordBtnLabel.textContent = "Stop & Score";
      els.recordStatus.textContent = "Listening... speak clearly";
      drawLiveWaveform();
    } catch (_err) {
      els.recordStatus.textContent = "Microphone access denied. Use the text box below instead.";
    }
  }

  function stopRecording() {
    state.isRecording = false;
    if (state.animationId) cancelAnimationFrame(state.animationId);
    if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
      state.mediaRecorder.stop();
    }
    if (state.stream) {
      state.stream.getTracks().forEach((t) => t.stop());
      state.stream = null;
    }
    if (state.audioContext) {
      state.audioContext.close().catch(() => {});
      state.audioContext = null;
    }
    els.recordBtn.classList.remove("recording");
    els.recordBtnLabel.textContent = "Tap to Speak";
    els.recordStatus.textContent = "Analyzing pronunciation...";
    drawIdleWaveform();
  }

  async function submitEvaluation({ audioBlob = null, transcript = "" }) {
    const drill = getActiveDrill();
    if (!drill) return;

    const form = new FormData();
    form.append("user_id", state.userId);
    form.append("drill_id", drill.id);
    form.append("target_text", drill.target_text);
    form.append("model", getSelectedModel());
    if (transcript) form.append("transcript", transcript);
    if (audioBlob) form.append("audio", audioBlob, "attempt.webm");

    els.recordBtn.disabled = true;
    els.submitTextBtn.disabled = true;
    els.recordStatus.textContent = `Evaluating with ${getSelectedModel()}...`;

    try {
      const res = await fetch("/api/evaluate", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) {
        els.recordStatus.textContent = data.detail || "Evaluation failed.";
        return;
      }

      if (data.progress) {
        state.progress = data.progress;
        renderProgress();
        renderTracks();
        renderActiveDrill();
      }
      renderFeedback(data);
      els.recordStatus.textContent = "Ready to record";
    } catch (_err) {
      els.recordStatus.textContent = "Network error while scoring. Please try again.";
    } finally {
      els.recordBtn.disabled = false;
      els.submitTextBtn.disabled = false;
    }
  }

  function colorForScore(score) {
    if (score >= 80) return "var(--green)";
    if (score >= 60) return "var(--amber)";
    return "var(--red)";
  }

  function renderFeedback(data) {
    const ev = data.evaluation || {};
    const acc = Number(ev.accuracy_score ?? 0);
    const flu = Number(ev.fluency_score ?? 0);
    const pro = Number(ev.prosody_score ?? 0);

    els.scoreAccuracy.textContent = `${acc}%`;
    els.scoreAccuracy.style.color = colorForScore(acc);
    els.scoreFluency.textContent = `${flu}%`;
    els.scoreFluency.style.color = colorForScore(flu);
    els.scoreProsody.textContent = `${pro}%`;
    els.scoreProsody.style.color = colorForScore(pro);

    els.feedbackModel.textContent = `Evaluated with ${data.model_used}`;
    const lastAttempt = state.progress?.recent_attempts?.[0];
    els.feedbackXpBadge.textContent = lastAttempt ? `+${lastAttempt.xp_earned} XP` : "+XP";

    els.feedbackHeard.textContent = ev.heard_text || "—";
    els.feedbackStrengths.textContent = ev.strengths || "Clear effort.";
    els.feedbackTip.textContent = ev.coaching_tip || "Keep practicing steadily.";
    els.feedbackNext.textContent = ev.next_focus || "Try one more take for smoother rhythm.";

    els.feedbackPhonemes.innerHTML = "";
    (ev.problem_phonemes || []).forEach((ph) => {
      const chip = document.createElement("span");
      chip.className = "chip red";
      chip.textContent = ph;
      els.feedbackPhonemes.appendChild(chip);
    });

    els.feedbackCard.classList.remove("hidden");
  }

  function appendChatMsg(role, text) {
    const div = document.createElement("div");
    div.className = `chat-msg ${role}`;
    div.textContent = text;
    els.chatLog.appendChild(div);
    els.chatLog.scrollTop = els.chatLog.scrollHeight;
  }

  async function handleChatSubmit(event) {
    event.preventDefault();
    const msg = els.chatInput.value.trim();
    if (!msg) return;
    els.chatInput.value = "";
    appendChatMsg("user", msg);
    appendChatMsg("assistant", `Thinking with ${getSelectedModel()}...`);
    const placeholder = els.chatLog.lastElementChild;

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: state.userId,
          message: msg,
          model: getSelectedModel(),
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        placeholder.textContent = data.detail || "Could not reach the AI coach.";
        return;
      }
      placeholder.textContent = data.reply;
    } catch (_err) {
      placeholder.textContent = "Network error while contacting Sama.";
    }
  }

  function bindEvents() {
    els.modelSelect.addEventListener("change", () => {
      localStorage.setItem(MODEL_STORAGE_KEY, els.modelSelect.value);
    });
    els.refreshModelsBtn.addEventListener("click", () => loadModels(true));
    els.listenNormalBtn.addEventListener("click", () => speakTarget(1.0));
    els.listenSlowBtn.addEventListener("click", () => speakTarget(0.7));
    els.tipToggleBtn.addEventListener("click", () => {
      els.drillTipBox.classList.toggle("hidden");
    });
    els.recordBtn.addEventListener("click", toggleRecording);
    els.submitTextBtn.addEventListener("click", () => {
      const txt = els.transcriptInput.value.trim();
      if (!txt) return;
      submitEvaluation({ transcript: txt });
      els.transcriptInput.value = "";
    });
    els.retryDrillBtn.addEventListener("click", () => {
      els.feedbackCard.classList.add("hidden");
    });
    els.nextDrillBtn.addEventListener("click", () => {
      const idx = state.flatDrills.findIndex((d) => d.id === state.activeDrillId);
      const next = state.flatDrills[(idx + 1) % state.flatDrills.length];
      if (next) {
        state.activeDrillId = next.id;
        els.feedbackCard.classList.add("hidden");
        els.previewAudio.classList.add("hidden");
        els.drillTipBox.classList.add("hidden");
        renderTracks();
        renderActiveDrill();
      }
    });
    els.refillHeartsBtn.addEventListener("click", async () => {
      const res = await fetch("/api/hearts/refill", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: state.userId }),
      });
      if (res.ok) {
        state.progress = await res.json();
        renderProgress();
      }
    });
    els.chatForm.addEventListener("submit", handleChatSubmit);
  }

  async function init() {
    drawIdleWaveform();
    bindEvents();
    await Promise.all([loadModels(false), loadCurriculum(), loadProgress()]);
  }

  init();
})();
