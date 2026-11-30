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

const DEFAULT_MIC_HINT = "Bolne ke liye ek baar dabayein · Tap once to speak";
const TOUR_STORAGE_KEY = "bolo_hisaab_tour_seen_v1";
const DEFAULT_TAB_STORAGE_KEY = "bolo_hisaab_default_tab_v1";
const SHORT_MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];
let deferredInstallPrompt = null;

const FOLLOWUP_STATES = new Set([
  "confirm",
  "confirm_large_advance",
  "disambiguate_name",
  "ask_field",
  "correct_field",
  "confirm_undo",
  "confirm_add_staff",
]);

function localOffsetDateISO(offsetDays = 0) {
  const dt = new Date();
  dt.setDate(dt.getDate() + Number(offsetDays));
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, "0");
  const d = String(dt.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

const appState = {
  activeTab: "speak",
  selectedMonth: localTodayISO().slice(0, 7),
  clientMode: false,
  lang: "hi",
  pending: null,
  staff: [],
  lastReplyText: "",
  lastReplyLang: "hi-IN",
  lastSource: "voice",
  fbStaff: null,
  fbAction: null,
  fbAmount: null,
  fbDate: localTodayISO(),
};

const UI_COPY = {
  hi: {
    greeting: "Boliye, kya likhna hai?",
    examplesLabel: "Aise bolein (tap to try):",
    moreExamples: "Aur examples",
    inputPlaceholder: "Bolein ya yahan likhein…",
    repeatLabel: "Dobara Sunein",
    primaryChips: [
      "Ramesh ne kal chhutti li",
      "Sunita ko dhai hazaar advance diya",
      "Ramesh ka hisaab bata",
    ],
    moreChips: ["Suni ne kal chhutti li", "Last wala hata do"],
    fbDateLabel: "Tareekh (Date)",
    fbDateYesterday: "Kal (Beeta)",
    fbDateToday: "Aaj",
    fbDateTomorrow: "Kal (Aane wala)",
  },
  en: {
    greeting: "Speak now, what should I record?",
    examplesLabel: "Try saying (tap to try):",
    moreExamples: "More examples",
    inputPlaceholder: "Speak or type here…",
    repeatLabel: "Repeat Voice",
    primaryChips: [
      "Ramesh took leave yesterday",
      "Gave Sunita 2500 advance",
      "Ramesh salary summary",
    ],
    moreChips: ["Suni took leave yesterday", "Undo last entry"],
    fbDateLabel: "Date",
    fbDateYesterday: "Yesterday",
    fbDateToday: "Today",
    fbDateTomorrow: "Tomorrow",
  },
};

function getGreetingPrompt() {
  return (UI_COPY[appState.lang] || UI_COPY.hi).greeting;
}

function getSelectedTtsLang() {
  return appState.lang === "en" ? "en-IN" : "hi-IN";
}

function applyLanguageCopy(lang = appState.lang) {
  const copy = UI_COPY[lang] || UI_COPY.hi;
  if (els.promptHeading) els.promptHeading.textContent = copy.greeting;
  if (els.examplesLabel) els.examplesLabel.textContent = copy.examplesLabel;
  if (els.moreExamplesSummary) els.moreExamplesSummary.textContent = copy.moreExamples;
  if (els.typedInput) els.typedInput.placeholder = copy.inputPlaceholder;
  if (els.btnRepeatVoice) {
    const labelSpan = els.btnRepeatVoice.querySelector("span");
    if (labelSpan) labelSpan.textContent = copy.repeatLabel;
    els.btnRepeatVoice.setAttribute("aria-label", copy.repeatLabel);
  }
  const updateChips = (selector, texts) => {
    document.querySelectorAll(selector).forEach((chip, i) => {
      if (texts[i] !== undefined) {
        chip.textContent = texts[i];
        chip.dataset.text = texts[i];
      }
    });
  };
  updateChips("#sample-chips .sample-chip", copy.primaryChips);
  updateChips(".more-chips-wrap .chip-grid .sample-chip", copy.moreChips);
  if (els.fbDateLabel) els.fbDateLabel.textContent = copy.fbDateLabel;
  const dateCopyMap = {
    "-1": copy.fbDateYesterday,
    "0": copy.fbDateToday,
    "1": copy.fbDateTomorrow,
  };
  els.fallbackPanel?.querySelectorAll("[data-date-offset]").forEach((btn) => {
    const label = dateCopyMap[btn.dataset.dateOffset];
    if (label) btn.textContent = label;
  });
}

const els = {
  micBtn: document.getElementById("mic-btn"),
  micHint: document.getElementById("mic-hint"),
  promptHeading: document.getElementById("prompt-heading"),
  examplesLabel: document.querySelector(".examples-label"),
  moreExamplesSummary: document.querySelector(".more-chips-wrap summary"),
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
  btnMonthPrev: document.getElementById("btn-month-prev"),
  btnMonthNext: document.getElementById("btn-month-next"),
  ledgerMonthLabel: document.getElementById("ledger-month-label"),
  voiceEnginePill: document.getElementById("voice-engine-pill"),
  storagePill: document.getElementById("storage-pill"),
  btnMute: document.getElementById("btn-mute"),
  btnHelp: document.getElementById("btn-help"),
  btnInstall: document.getElementById("btn-install"),
  tourOverlay: document.getElementById("tour-overlay"),
  btnTourStart: document.getElementById("btn-tour-start"),
  btnResetTrigger: document.getElementById("btn-reset-trigger"),
  resetConfirmBox: document.getElementById("reset-confirm-box"),
  btnResetConfirm: document.getElementById("btn-reset-confirm"),
  btnResetCancel: document.getElementById("btn-reset-cancel"),
  devInfoDrawer: document.getElementById("dev-info-drawer"),
  chkAutoListen: document.getElementById("chk-auto-listen"),
  fallbackPanel: document.getElementById("fallback-panel"),
  fbStaffRow: document.getElementById("fb-staff-row"),
  fbAmountGroup: document.getElementById("fb-amount-group"),
  fbCustomAmt: document.getElementById("fb-custom-amt"),
  fbDateLabel: document.getElementById("fb-date-label"),
  fbCustomDate: document.getElementById("fb-custom-date"),
  fbValidationMsg: document.getElementById("fb-validation-msg"),
  fbSubmitBtn: document.getElementById("fb-submit-btn"),
  dbgRaw: document.getElementById("dbg-raw"),
  dbgNorm: document.getElementById("dbg-norm"),
  dbgState: document.getElementById("dbg-state"),
  dbgSource: document.getElementById("dbg-source"),
};

function hasSeenTour() {
  try {
    return window.localStorage.getItem(TOUR_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function markTourSeen() {
  try {
    window.localStorage.setItem(TOUR_STORAGE_KEY, "1");
  } catch {
    // Ignore storage failures in private browsing
  }
}

function openTour() {
  if (!els.tourOverlay) return;
  if (recognizer.listening) {
    recognizer.stop();
  }
  els.tourOverlay.classList.remove("hidden");
  els.btnTourStart?.focus();
}

function closeTour({ markSeen = true } = {}) {
  if (!els.tourOverlay) return;
  els.tourOverlay.classList.add("hidden");
  if (markSeen) markTourSeen();
}

function formatMonthLabel(ym) {
  const [y, m] = String(ym || "").split("-").map(Number);
  if (!y || !m || m < 1 || m > 12) return String(ym || "");
  return `${SHORT_MONTHS[m - 1]} ${y}`;
}

function shiftMonth(ym, delta) {
  const [y, m] = String(ym || localTodayISO().slice(0, 7)).split("-").map(Number);
  const baseYear = Number.isFinite(y) ? y : new Date().getFullYear();
  const baseMon = Number.isFinite(m) ? m : new Date().getMonth() + 1;
  const idx = baseYear * 12 + (baseMon - 1) + delta;
  const nextYear = Math.floor(idx / 12);
  const nextMon = ((idx % 12) + 12) % 12 + 1;
  return `${String(nextYear).padStart(4, "0")}-${String(nextMon).padStart(2, "0")}`;
}

function updateMonthLabel() {
  if (!els.ledgerMonthLabel) return;
  els.ledgerMonthLabel.textContent = formatMonthLabel(appState.selectedMonth);
}

function getDefaultTab() {
  try {
    return window.localStorage.getItem(DEFAULT_TAB_STORAGE_KEY) === "quick" ? "quick" : "speak";
  } catch {
    return "speak";
  }
}

function updateDefaultTabButtons(tabName) {
  document.querySelectorAll(".default-tab-btn[data-default-tab]").forEach((btn) => {
    const active = btn.dataset.defaultTab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
}

function setDefaultTab(tabName) {
  const normalized = tabName === "quick" ? "quick" : "speak";
  try {
    window.localStorage.setItem(DEFAULT_TAB_STORAGE_KEY, normalized);
  } catch {
    // Ignore storage failures in private browsing
  }
  updateDefaultTabButtons(normalized);
}

function setMicHint(text = DEFAULT_MIC_HINT) {
  if (!els.micHint) return;
  const trimmed = String(text || "").trim();
  els.micHint.textContent = trimmed || DEFAULT_MIC_HINT;
  els.micHint.classList.remove("hidden");
}

function updateQuickActionState() {
  if (!els.fbSubmitBtn || !els.fbValidationMsg) return;
  const staffOk = Boolean(appState.fbStaff);
  const actionOk = Boolean(appState.fbAction);
  const amtVal = Number(els.fbCustomAmt?.value?.trim() || appState.fbAmount || 0);
  const needsAmount = appState.fbAction === "advance";
  const amountOk = !needsAmount || (Number.isFinite(amtVal) && amtVal > 0);

  let prompt = "";
  if (!staffOk) {
    prompt = "1. Pehle staff chunein";
  } else if (!actionOk) {
    prompt = `2. ${appState.fbStaff} ke liye kaam chunein`;
  } else if (!amountOk) {
    prompt = "3. Advance rakam chunein ya likhein (₹)";
  }

  const ready = staffOk && actionOk && amountOk;
  els.fbSubmitBtn.disabled = !ready;
  els.fbValidationMsg.textContent = prompt;
  els.fbValidationMsg.classList.toggle("hidden", ready);
}

function resetQuickActionSelections() {
  appState.fbStaff = null;
  appState.fbAction = null;
  appState.fbAmount = null;
  appState.fbDate = localTodayISO();
  if (els.fbCustomAmt) els.fbCustomAmt.value = "";
  if (els.fbCustomDate) els.fbCustomDate.value = appState.fbDate;
  els.fallbackPanel?.querySelectorAll("[data-action]").forEach((b) => b.classList.remove("selected"));
  els.fallbackPanel?.querySelectorAll("[data-amt]").forEach((b) => b.classList.remove("selected"));
  els.fallbackPanel?.querySelectorAll("[data-date-offset]").forEach((b) => {
    b.classList.toggle("selected", b.dataset.dateOffset === "0");
  });
  els.fbAmountGroup?.classList.add("hidden");
  renderFallbackStaffButtons();
  updateQuickActionState();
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
    setMicHint("Sun raha hoon… rokne ke liye dobara dabayein");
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
    setMicHint(DEFAULT_MIC_HINT);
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
      setMicHint("Speech unavailable here — use Likho or type.");
      switchMainTab("quick");
    } else if (err === "not-allowed" || err === "service-not-allowed" || err === "NotAllowedError") {
      setMicHint(
        isAuto
          ? "Jawab dene ke liye mic dabayein"
          : "Microphone blocked. Allow mic permission or type below."
      );
    } else if (err === "no-speech") {
      handleUtterance("", "voice");
    } else {
      setMicHint(`Mic error (${err}). Dobara dabayein ya neeche likhein.`);
    }
  },
});

async function refreshLedger() {
  const month = appState.selectedMonth || localTodayISO().slice(0, 7);
  appState.selectedMonth = month;
  updateMonthLabel();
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
      updateQuickActionState();
    });
  });
}

async function handleUtterance(utterance, source = "voice") {
  appState.lastSource = source;
  if (utterance) {
    els.typedInput.value = utterance;
  }

  setMicHint(appState.lang === "en" ? "Understanding…" : "Samajh raha hoon…");
  try {
    const res = await sendTurn({
      utterance,
      source,
      pending: appState.pending,
      lang: appState.lang,
      clientMode: appState.clientMode,
    });

    appState.pending = res.pending;
    appState.lastReplyText = res.reply_text;
    appState.lastReplyLang = res.reply_lang || getSelectedTtsLang();

    setMicHint(DEFAULT_MIC_HINT);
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
      const savedMonth = res.saved_entries?.[0]?.entry_date?.slice(0, 7);
      const undoMonth = res.card?.type === "undo_done" ? res.card?.breakdowns?.[0]?.month : null;
      const targetMonth = savedMonth || undoMonth;
      if (targetMonth && /^\d{4}-\d{2}$/.test(targetMonth)) {
        appState.selectedMonth = targetMonth;
      }
      await refreshLedger();
    }

    if (
      (appState.activeTab === "speak" || appState.activeTab === "quick") &&
      (res.card?.type || res.worker_messages?.length)
    ) {
      requestAnimationFrame(() => {
        els.replyBanner.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    }

    speakText(res.reply_text, res.reply_lang || getSelectedTtsLang(), {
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
    els.replyText.textContent =
      appState.lang === "en"
        ? "Could not reach the server. Please try again."
        : "Server se connection nahi hua. Kripya dobara try karein.";
    setMicHint(String(err.message || err));
  }
}

async function performConfirmedReset() {
  stopSpeaking();
  if (recognizer.listening) recognizer.stop();
  await resetDemo(appState.clientMode);
  appState.pending = null;
  appState.lastReplyText = "";
  appState.lastReplyLang = getSelectedTtsLang();
  els.typedInput.value = "";
  els.cardContainer.innerHTML = "";
  els.workerPhoneContainer.classList.add("hidden");
  els.replyBanner.classList.add("hidden");
  setMicHint(DEFAULT_MIC_HINT);
  setStateBadge("idle", false);
  updateDebugDrawer({ raw: "—", normalized: "—", state: "idle", parseSource: "rules" });
  resetQuickActionSelections();
  els.resetConfirmBox?.classList.add("hidden");
  if (els.devInfoDrawer) els.devInfoDrawer.open = false;
  appState.selectedMonth = localTodayISO().slice(0, 7);
  switchMainTab(getDefaultTab());
  await refreshLedger();
}

function isStandaloneMode() {
  return Boolean(
    window.matchMedia?.("(display-mode: standalone)")?.matches ||
      window.navigator.standalone === true
  );
}

function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
}

function wireInstallPrompt() {
  if (isStandaloneMode()) {
    els.btnInstall?.classList.add("hidden");
    return;
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    if (!isStandaloneMode()) {
      els.btnInstall?.classList.remove("hidden");
    }
  });

  els.btnInstall?.addEventListener("click", async () => {
    if (!deferredInstallPrompt) return;
    const promptEvent = deferredInstallPrompt;
    deferredInstallPrompt = null;
    els.btnInstall.classList.add("hidden");
    promptEvent.prompt();
    try {
      await promptEvent.userChoice;
    } catch {
      // Ignore user prompt dismissal errors
    }
  });

  window.addEventListener("appinstalled", () => {
    deferredInstallPrompt = null;
    els.btnInstall?.classList.add("hidden");
  });
}

function wireEvents() {
  wireInstallPrompt();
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
        setMicHint(
          appState.lang === "en"
            ? "Voice is muted — tap 'Awaaz Off' above to unmute."
            : "Awaaz band hai — upar 'Awaaz Off' button se chalu karein."
        );
        return;
      }
      const text = appState.lastReplyText || getGreetingPrompt();
      const lang = appState.lastReplyText ? appState.lastReplyLang : getSelectedTtsLang();
      speakText(text, lang);
    });
  }

  document.querySelectorAll(".lang-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".lang-chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      const speechLang = chip.dataset.lang || "hi-IN";
      recognizer.setLang(speechLang);
      appState.lang = speechLang.startsWith("en") ? "en" : "hi";
      applyLanguageCopy(appState.lang);
      if (!appState.lastReplyText) {
        appState.lastReplyLang = getSelectedTtsLang();
      }
    });
  });

  document.querySelectorAll(".sample-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      handleUtterance(chip.dataset.text, "chip");
    });
  });

  els.btnMute.addEventListener("click", () => {
    const nowMuted = toggleMute();
    els.btnMute.textContent = nowMuted ? "🔇 Awaaz Off" : "🔊 Awaaz On";
    els.btnMute.setAttribute("aria-pressed", String(nowMuted));
  });

  els.btnHelp?.addEventListener("click", () => {
    openTour();
  });

  els.btnTourStart?.addEventListener("click", () => {
    closeTour({ markSeen: true });
  });

  els.tourOverlay?.addEventListener("click", (e) => {
    if (e.target === els.tourOverlay) {
      closeTour({ markSeen: true });
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && els.tourOverlay && !els.tourOverlay.classList.contains("hidden")) {
      closeTour({ markSeen: true });
    }
  });

  // Safe 2-step confirmed reset in Demo / Developer Info
  els.btnResetTrigger?.addEventListener("click", () => {
    els.resetConfirmBox?.classList.remove("hidden");
  });
  els.btnResetCancel?.addEventListener("click", () => {
    els.resetConfirmBox?.classList.add("hidden");
  });
  els.btnResetConfirm?.addEventListener("click", performConfirmedReset);

  // Hisaab month stepper (Prev / Next month)
  els.btnMonthPrev?.addEventListener("click", () => {
    appState.selectedMonth = shiftMonth(appState.selectedMonth, -1);
    updateMonthLabel();
    refreshLedger();
  });
  els.btnMonthNext?.addEventListener("click", () => {
    appState.selectedMonth = shiftMonth(appState.selectedMonth, 1);
    updateMonthLabel();
    refreshLedger();
  });

  // Configurable default landing tab (Bolo vs Likho)
  document.querySelectorAll(".default-tab-btn[data-default-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      setDefaultTab(btn.dataset.defaultTab);
    });
  });

  // Hisaab sub-tabs (Staff | History)
  document.querySelectorAll(".tab-btn[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn[data-tab]").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  // Likho (Quick Action) buttons — require explicit selection
  els.fallbackPanel.querySelectorAll("[data-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      els.fallbackPanel.querySelectorAll("[data-action]").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      appState.fbAction = btn.dataset.action;
      els.fbAmountGroup.classList.toggle("hidden", appState.fbAction !== "advance");
      updateQuickActionState();
    });
  });

  els.fallbackPanel.querySelectorAll("[data-amt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      els.fallbackPanel.querySelectorAll("[data-amt]").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      appState.fbAmount = btn.dataset.amt;
      els.fbCustomAmt.value = btn.dataset.amt;
      updateQuickActionState();
    });
  });

  els.fbCustomAmt?.addEventListener("input", () => {
    appState.fbAmount = els.fbCustomAmt.value.trim() || null;
    els.fallbackPanel.querySelectorAll("[data-amt]").forEach((b) => b.classList.remove("selected"));
    updateQuickActionState();
  });

  els.fallbackPanel.querySelectorAll("[data-date-offset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      els.fallbackPanel.querySelectorAll("[data-date-offset]").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      appState.fbDate = localOffsetDateISO(Number(btn.dataset.dateOffset));
      if (els.fbCustomDate) els.fbCustomDate.value = appState.fbDate;
    });
  });

  const handleCustomDateChange = () => {
    const val = els.fbCustomDate?.value?.trim();
    appState.fbDate = val || localTodayISO();
    els.fallbackPanel?.querySelectorAll("[data-date-offset]").forEach((b) => b.classList.remove("selected"));
  };
  els.fbCustomDate?.addEventListener("input", handleCustomDateChange);
  els.fbCustomDate?.addEventListener("change", handleCustomDateChange);

  els.fbSubmitBtn.addEventListener("click", () => {
    if (els.fbSubmitBtn.disabled) return;
    const staff = appState.fbStaff;
    const action = appState.fbAction;
    if (!staff || !action) return;
    const dateIso = appState.fbDate || localTodayISO();
    let phrase = "";
    if (appState.lang === "en") {
      if (action === "full_leave") phrase = `${staff} took leave on ${dateIso}`;
      else if (action === "half_leave") phrase = `${staff} half day leave on ${dateIso}`;
      else {
        const amt = els.fbCustomAmt.value.trim() || appState.fbAmount;
        if (!amt || Number(amt) <= 0) return;
        phrase = `Gave ${staff} ${amt} advance on ${dateIso}`;
      }
    } else {
      if (action === "full_leave") phrase = `${staff} ne ${dateIso} chhutti li`;
      else if (action === "half_leave") phrase = `${staff} aadhe din ki chhutti ${dateIso}`;
      else {
        const amt = els.fbCustomAmt.value.trim() || appState.fbAmount;
        if (!amt || Number(amt) <= 0) return;
        phrase = `${staff} ko ${amt} advance diya ${dateIso}`;
      }
    }
    resetQuickActionSelections();
    handleUtterance(phrase, "typed");
  });
}

async function init() {
  registerServiceWorker();
  wireEvents();
  const defaultTab = getDefaultTab();
  updateDefaultTabButtons(defaultTab);
  switchMainTab(defaultTab);
  updateMonthLabel();
  if (els.fbCustomDate) els.fbCustomDate.value = appState.fbDate;
  applyLanguageCopy(appState.lang);
  updateQuickActionState();
  if (!hasSeenTour()) {
    openTour();
  }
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
    setMicHint("Is browser mein mic support nahi — Likho tab ya neeche likhein.");
  }
}

init();
