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
  activeTab: "speak",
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
  typedForm: document.getElementById("typed-form"),
  typedInput: document.getElementById("typed-input"),
  btnRepeatVoice: document.getElementById("btn-repeat-voice"),
  replyBanner: document.getElementById("reply-banner"),
  replyText: document.getElementById("reply-text"),
  cardContainer: document.getElementById("card-container"),
  workerPhoneContainer: document.getElementById("worker-phone-container"),
  responseZone: document.getElementById("response-zone"),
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
  dbgRaw: document.getElementById("dbg-raw"),
  dbgNorm: document.getElementById("dbg-norm"),
  dbgState: document.getElementById("dbg-state"),
  dbgSource: document.getElementById("dbg-source"),
};

function setMicHint(text = "") {
  if (!els.micHint) return;
  const trimmed = String(text || "").trim();
  els.micHint.textContent = trimmed;
  els.micHint.classList.toggle("hidden", !trimmed);
}

function switchMainTab(tabName) {
  appState.activeTab = tabName;
  if (tabName !== "speak" && recognizer.listening) {
    recognizer.stop();
  }
  document.querySelectorAll(".primary-tab-btn[data-main-tab]").forEach((btn) => {
    const active = btn.dataset.mainTab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".main-tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `panel-${tabName}`);
  });
  if (els.responseZone) {
    els.responseZone.classList.toggle("hidden", tabName === "ledger");
  }
}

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
  if (listening || !state || state === "idle") {
    els.stateBadge.textContent = "";
    els.stateBadge.classList.add("hidden");
    return;
  }
  const labels = {
    confirm: "Confirm",
    confirm_large_advance: "2nd Confirm",
    disambiguate_name: "Clarify Name",
    ask_field: "Missing Info",
    correct_field: "Fix Field",
    confirm_undo: "Confirm Undo",
    confirm_add_staff: "New Staff",
  };
  const label = labels[state];
  if (!label) {
    els.stateBadge.textContent = "";
    els.stateBadge.classList.add("hidden");
    return;
  }
  els.stateBadge.textContent = label;
  els.stateBadge.classList.add("confirming");
}

const recognizer = new VoiceRecognizer({
  onStart: () => {
    stopSpeaking();
    els.micBtn.classList.add("listening");
    els.micBtn.setAttribute("aria-label", "Tap to stop listening");
    els.micBtn.setAttribute("aria-pressed", "true");
    els.typedForm.classList.add("listening");
    els.typedInput.value = "";
    setMicHint("Listening… tap stop when done");
    setStateBadge(appState.pending?.state || "idle", true);
  },
  onInterim: (text) => {
    if (text) els.typedInput.value = text;
  },
  onEnd: () => {
    els.micBtn.classList.remove("listening");
    els.micBtn.setAttribute("aria-label", "Tap to speak");
    els.micBtn.setAttribute("aria-pressed", "false");
    els.typedForm.classList.remove("listening");
    setMicHint("");
    setStateBadge(appState.pending?.state || "idle", false);
  },
  onFinal: (transcript) => {
    if (transcript) {
      els.typedInput.value = transcript;
      handleUtterance(transcript, "voice");
    } else {
      handleUtterance("", "voice");
    }
  },
  onError: (err, { isAuto = false } = {}) => {
    els.micBtn.classList.remove("listening");
    els.micBtn.setAttribute("aria-label", "Tap to speak");
    els.micBtn.setAttribute("aria-pressed", "false");
    els.typedForm.classList.remove("listening");
    setStateBadge(appState.pending?.state || "idle", false);
    if (err === "unsupported") {
      setMicHint("Speech unavailable here — use Quick Action or type.");
      switchMainTab("quick");
    } else if (err === "not-allowed" || err === "service-not-allowed" || err === "NotAllowedError") {
      setMicHint(
        isAuto
          ? "Tap mic to reply (auto-listen blocked by browser)"
          : "Microphone blocked. Allow mic permission or type below."
      );
    } else if (err === "no-speech") {
      handleUtterance("", "voice");
    } else {
      setMicHint(`Mic error (${err}). Tap to retry or type below.`);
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
    els.typedInput.value = utterance;
  }

  setMicHint("Processing…");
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

    setMicHint("");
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
      switchMainTab("quick");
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

    if (appState.activeTab === "quick" && res.card?.type) {
      els.replyBanner.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    speakText(res.reply_text, res.reply_lang || "hi-IN", {
      onEnd: () => {
        if (
          source === "voice" &&
          appState.activeTab === "speak" &&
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
    setMicHint(String(err.message || err));
  }
}

function wireEvents() {
  document.querySelectorAll(".primary-tab-btn[data-main-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchMainTab(btn.dataset.mainTab);
    });
  });

  els.micBtn.addEventListener("click", () => {
    startMicSafely({ isAuto: false });
  });

  els.typedForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = els.typedInput.value.trim();
    if (!val) return;
    els.typedInput.value = "";
    handleUtterance(val, "typed");
  });

  if (els.btnRepeatVoice) {
    els.btnRepeatVoice.addEventListener("click", () => {
      if (recognizer.listening) recognizer.stop();
      if (isMuted()) {
        setMicHint("Voice output is muted — tap 🔊 in the top bar to unmute.");
        return;
      }
      const text = appState.lastReplyText || "Boliye, kya likhna hai?";
      const lang = appState.lastReplyText ? appState.lastReplyLang : "hi-IN";
      speakText(text, lang);
    });
  }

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

  els.btnMute.addEventListener("click", () => {
    const nowMuted = toggleMute();
    els.btnMute.textContent = nowMuted ? "🔇" : "🔊";
    els.btnMute.setAttribute("aria-pressed", String(nowMuted));
  });

  els.btnReset.addEventListener("click", async () => {
    stopSpeaking();
    if (recognizer.listening) recognizer.stop();
    await resetDemo(appState.clientMode);
    appState.pending = null;
    appState.lastReplyText = "";
    els.typedInput.value = "";
    els.cardContainer.innerHTML = "";
    els.workerPhoneContainer.classList.add("hidden");
    els.replyBanner.classList.add("hidden");
    setMicHint("");
    setStateBadge("idle", false);
    updateDebugDrawer({ raw: "—", normalized: "—", state: "idle", parseSource: "rules" });
    switchMainTab("speak");
    await refreshLedger();
  });

  // Ledger sub-tabs (Staff | History)
  document.querySelectorAll(".tab-btn[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn[data-tab]").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  // Quick Action buttons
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
    setMicHint("Browser speech unavailable — use Quick Action or type below.");
  }
}

init();
