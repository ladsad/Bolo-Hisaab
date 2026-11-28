import {
  fetchHealth,
  fetchLedger,
  localTodayISO,
  resetDemo,
  sendTurn,
} from "./api.js";
import { VoiceRecognizer } from "./speech.js";
import { isMuted, isSpeaking, speakText, stopSpeaking, toggleMute } from "./tts.js";
import {
  renderCard,
  renderEntriesTab,
  renderStaffTab,
  renderWorkerMessages,
} from "./ui.js";

const FOLLOWUP_STATES = new Set([
  "confirm",
  "confirm_large_advance",
  "disambiguate_name",
  "ask_field",
  "correct_field",
  "confirm_undo",
  "confirm_add_staff",
]);

const appState = {
  clientMode: false,
  pending: null,
  staff: [],
  lastReplyText: "",
  lastReplyLang: "hi-IN",
  lastSource: "voice",
  fbStaff: null,
  fbAction: null,
  fbAmount: null,
};

const els = {
  micBtn: document.getElementById("mic-btn"),
  micHint: document.getElementById("mic-hint"),
  promptHeading: document.getElementById("prompt-heading"),
  stateBadge: document.getElementById("state-badge"),
  transcriptText: document.getElementById("transcript-text"),
  typedForm: document.getElementById("typed-form"),
  typedInput: document.getElementById("typed-input"),
  replyBanner: document.getElementById("reply-banner"),
  replyText: document.getElementById("reply-text"),
  btnReplayReply: document.getElementById("btn-replay-reply"),
  btnReplayGreeting: document.getElementById("btn-replay-greeting"),
  cardContainer: document.getElementById("card-container"),
  workerPhoneContainer: document.getElementById("worker-phone-container"),
  tabStaff: document.getElementById("tab-staff"),
  tabEntries: document.getElementById("tab-entries"),
  voiceEnginePill: document.getElementById("voice-engine-pill"),
  storagePill: document.getElementById("storage-pill"),
  btnMute: document.getElementById("btn-mute"),
  btnReset: document.getElementById("btn-reset"),
  chkAutoListen: document.getElementById("chk-auto-listen"),
  fallbackPanel: document.getElementById("fallback-panel"),
  fbStaffRow: document.getElementById("fb-staff-row"),
  fbAmountGroup: document.getElementById("fb-amount-group"),
  fbCustomAmt: document.getElementById("fb-custom-amt"),
  fbSubmitBtn: document.getElementById("fb-submit-btn"),
  btnCloseFallback: document.getElementById("btn-close-fallback"),
  btnOpenFallback: document.getElementById("btn-open-fallback"),
  dbgRaw: document.getElementById("dbg-raw"),
  dbgNorm: document.getElementById("dbg-norm"),
  dbgState: document.getElementById("dbg-state"),
  dbgSource: document.getElementById("dbg-source"),
};

function updateDebugDrawer({ raw, normalized, state, parseSource }) {
  if (els.dbgRaw) els.dbgRaw.textContent = raw || "—";
  if (els.dbgNorm) els.dbgNorm.textContent = normalized || "—";
  if (els.dbgState) els.dbgState.textContent = state || "idle";
  if (els.dbgSource) els.dbgSource.textContent = parseSource || "rules";
}

function startMicSafely({ isAuto = false } = {}) {
  if (recognizer.listening) {
    recognizer.stop();
    return;
  }
  if (isSpeaking()) {
    stopSpeaking();
    setTimeout(() => {
      if (!isSpeaking() && !recognizer.listening) {
        recognizer.start({ isAuto });
      }
    }, 100);
    return;
  }
  recognizer.start({ isAuto });
}

function setStateBadge(state, listening = false) {
  els.stateBadge.className = "state-badge";
  if (listening) {
    els.stateBadge.textContent = "Listening";
    els.stateBadge.classList.add("listening");
    return;
  }
  const labels = {
    idle: "Ready",
    confirm: "Confirm",
    confirm_large_advance: "2nd Confirm",
    disambiguate_name: "Clarify Name",
    ask_field: "Missing Info",
    correct_field: "Fix Field",
    confirm_undo: "Confirm Undo",
    confirm_add_staff: "New Staff",
  };
  els.stateBadge.textContent = labels[state] || "Ready";
  if (state !== "idle") els.stateBadge.classList.add("confirming");
}

const recognizer = new VoiceRecognizer({
  onStart: () => {
    stopSpeaking();
    els.micBtn.classList.add("listening");
    els.micHint.textContent = "Listening… tap again or pause 2s to finish";
    setStateBadge(appState.pending?.state || "idle", true);
  },
  onInterim: (text) => {
    if (text) els.transcriptText.textContent = text;
  },
  onEnd: () => {
    els.micBtn.classList.remove("listening");
    els.micHint.textContent = "Tap mic & speak in Hindi, Hinglish, or English";
    setStateBadge(appState.pending?.state || "idle", false);
  },
  onFinal: (transcript) => {
    if (transcript) {
      els.transcriptText.textContent = transcript;
      handleUtterance(transcript, "voice");
    } else {
      handleUtterance("", "voice");
    }
  },
  onError: (err, { isAuto = false } = {}) => {
    els.micBtn.classList.remove("listening");
    setStateBadge(appState.pending?.state || "idle", false);
    if (err === "unsupported") {
      els.micHint.textContent = "Browser speech unavailable here — use Chrome/Safari or type below.";
      els.fallbackPanel.classList.remove("hidden");
    } else if (err === "not-allowed" || err === "service-not-allowed" || err === "NotAllowedError") {
      els.micHint.textContent = isAuto
        ? "Tap mic to reply (auto-listen blocked by browser)"
        : "Microphone blocked. Allow mic permission or use typed backup.";
    } else if (err === "no-speech") {
      handleUtterance("", "voice");
    } else {
      els.micHint.textContent = `Mic error (${err}). Tap to retry or type below.`;
    }
  },
});

async function refreshLedger() {
  const month = localTodayISO().slice(0, 7);
  try {
    const data = await fetchLedger(month, appState.clientMode);
    appState.staff = data.staff || [];
    renderStaffTab(els.tabStaff, data.breakdowns || []);
    renderEntriesTab(els.tabEntries, data.entries || []);
    renderFallbackStaffButtons();
  } catch {
    // Non-fatal
  }
}

function renderFallbackStaffButtons() {
  const staffList = appState.staff.length
    ? appState.staff
    : [{ name: "Ramesh" }, { name: "Sunita" }, { name: "Sunil" }];
  els.fbStaffRow.innerHTML = staffList
    .map(
      (s) =>
        `<button type="button" class="fb-btn ${appState.fbStaff === s.name ? "selected" : ""}" data-staff="${s.name}">${s.name}</button>`
    )
    .join("");
  els.fbStaffRow.querySelectorAll(".fb-btn").forEach((b) => {
    b.addEventListener("click", () => {
      appState.fbStaff = b.dataset.staff;
      renderFallbackStaffButtons();
    });
  });
}

async function handleUtterance(utterance, source = "voice") {
  appState.lastSource = source;
  if (utterance) {
    els.transcriptText.textContent = utterance;
  } else {
    els.transcriptText.textContent = "(silence / unclear audio)";
  }

  els.micHint.textContent = "Processing…";
  try {
    const res = await sendTurn({
      utterance,
      source,
      pending: appState.pending,
      clientMode: appState.clientMode,
    });

    appState.pending = res.pending;
    appState.lastReplyText = res.reply_text;
    appState.lastReplyLang = res.reply_lang || "hi-IN";

    els.replyBanner.classList.remove("hidden");
    els.replyText.textContent = res.reply_text;
    setStateBadge(res.state, false);
    updateDebugDrawer({
      raw: utterance || "(silence)",
      normalized: res.normalized_text || "",
      state: res.state,
      parseSource: res.parse_source || "rules",
    });

    if (res.show_fallback_controls) {
      els.fallbackPanel.classList.remove("hidden");
    }

    renderCard(els.cardContainer, res.card, (cmd) => handleUtterance(cmd, "chip"));

    if (res.worker_messages && res.worker_messages.length) {
      renderWorkerMessages(els.workerPhoneContainer, res.worker_messages, {
        onBeforeSpeak: () => {
          if (recognizer.listening) recognizer.stop();
        },
      });
    } else if (res.state !== "idle") {
      els.workerPhoneContainer.classList.add("hidden");
    }

    if (
      res.saved_entries?.length ||
      res.card?.type === "undo_done" ||
      res.card?.type === "staff_added" ||
      (res.ledger?.staff?.length && res.ledger.staff.length !== appState.staff.length)
    ) {
      await refreshLedger();
    }

    els.micHint.textContent =
      FOLLOWUP_STATES.has(res.state)
        ? "Speak your reply (e.g., Haan / Nahi) or tap a button below"
        : "Tap mic & speak in Hindi, Hinglish, or English";

    speakText(res.reply_text, res.reply_lang || "hi-IN", {
      onEnd: () => {
        if (
          source === "voice" &&
          els.chkAutoListen.checked &&
          recognizer.supported &&
          !isSpeaking() &&
          !recognizer.listening &&
          (FOLLOWUP_STATES.has(res.state) || (res.card?.type === "error" && !res.show_fallback_controls))
        ) {
          recognizer.start({ isAuto: true });
        }
      },
    });
  } catch (err) {
    els.replyBanner.classList.remove("hidden");
    els.replyText.textContent = "Server se connection nahi hua. Kripya dobara try karein.";
    els.micHint.textContent = String(err.message || err);
  }
}

function wireEvents() {
  els.micBtn.addEventListener("click", () => {
    startMicSafely({ isAuto: false });
  });

  if (els.btnReplayGreeting) {
    els.btnReplayGreeting.addEventListener("click", () => {
      if (recognizer.listening) recognizer.stop();
      if (isMuted()) {
        els.micHint.textContent = "Voice output is muted — tap 🔊 in the top bar to unmute.";
        return;
      }
      speakText("Boliye, kya likhna hai?", "hi-IN");
    });
  }

  els.typedForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = els.typedInput.value.trim();
    if (!val) return;
    els.typedInput.value = "";
    handleUtterance(val, "typed");
  });

  document.querySelectorAll(".lang-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".lang-chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      recognizer.setLang(chip.dataset.lang);
    });
  });

  document.querySelectorAll(".sample-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      handleUtterance(chip.dataset.text, "chip");
    });
  });

  els.btnReplayReply.addEventListener("click", () => {
    if (appState.lastReplyText) {
      if (recognizer.listening) recognizer.stop();
      if (isMuted()) {
        els.micHint.textContent = "Voice output is muted — tap 🔊 in the top bar to unmute.";
        return;
      }
      speakText(appState.lastReplyText, appState.lastReplyLang);
    }
  });

  els.btnMute.addEventListener("click", () => {
    const nowMuted = toggleMute();
    els.btnMute.textContent = nowMuted ? "🔇" : "🔊";
    els.btnMute.setAttribute("aria-pressed", String(nowMuted));
  });

  els.btnReset.addEventListener("click", async () => {
    stopSpeaking();
    await resetDemo(appState.clientMode);
    appState.pending = null;
    els.cardContainer.innerHTML = "";
    els.workerPhoneContainer.classList.add("hidden");
    els.replyBanner.classList.add("hidden");
    els.transcriptText.textContent = "Demo reset! Tap mic and say: “Ramesh ne kal chhutti li”";
    setStateBadge("idle", false);
    updateDebugDrawer({ raw: "—", normalized: "—", state: "idle", parseSource: "rules" });
    await refreshLedger();
  });

  // Tabs
  document.querySelectorAll(".tab-btn[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn[data-tab]").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  // Fallback keypad
  els.btnOpenFallback.addEventListener("click", () => {
    els.fallbackPanel.classList.toggle("hidden");
  });
  els.btnCloseFallback.addEventListener("click", () => {
    els.fallbackPanel.classList.add("hidden");
  });

  els.fallbackPanel.querySelectorAll("[data-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      els.fallbackPanel.querySelectorAll("[data-action]").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      appState.fbAction = btn.dataset.action;
      els.fbAmountGroup.classList.toggle("hidden", appState.fbAction !== "advance");
    });
  });

  els.fallbackPanel.querySelectorAll("[data-amt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      els.fallbackPanel.querySelectorAll("[data-amt]").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      appState.fbAmount = btn.dataset.amt;
      els.fbCustomAmt.value = btn.dataset.amt;
    });
  });

  els.fbSubmitBtn.addEventListener("click", () => {
    const staff = appState.fbStaff || "Ramesh";
    const action = appState.fbAction || "full_leave";
    let phrase = "";
    if (action === "full_leave") phrase = `${staff} ne aaj chhutti li`;
    else if (action === "half_leave") phrase = `${staff} aadhe din ki chhutti aaj`;
    else {
      const amt = els.fbCustomAmt.value.trim() || appState.fbAmount || "1000";
      phrase = `${staff} ko ${amt} advance diya aaj`;
    }
    els.fallbackPanel.classList.add("hidden");
    handleUtterance(phrase, "typed");
  });
}

async function init() {
  wireEvents();
  try {
    const health = await fetchHealth();
    appState.clientMode = health.storage === "client";
    els.storagePill.textContent = appState.clientMode ? "Browser Ledger" : "SQLite Ledger";
    els.voiceEnginePill.textContent = health.wispr_configured
      ? "Wispr Voice Active"
      : "Wispr key not set — Browser Voice active";
  } catch {
    els.voiceEnginePill.textContent = "Offline / Backend unreachable";
  }
  await refreshLedger();
  if (!recognizer.supported) {
    els.micHint.textContent = "Browser speech not supported here — type or tap a sample command.";
  }
}

init();
