let muted = false;
let speaking = false;
let safetyTimer = null;

export function isMuted() {
  return muted;
}

export function isSpeaking() {
  const nativeSpeaking = "speechSynthesis" in window ? window.speechSynthesis.speaking : false;
  return speaking || nativeSpeaking;
}

export function toggleMute() {
  muted = !muted;
  if (muted) {
    stopSpeaking();
  }
  return muted;
}

export function stopSpeaking() {
  if (safetyTimer) {
    clearTimeout(safetyTimer);
    safetyTimer = null;
  }
  speaking = false;
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

function pickVoice(targetLang) {
  if (!("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  if (!voices.length) return null;

  const exact = voices.find((v) => v.lang && v.lang.toLowerCase() === targetLang.toLowerCase());
  if (exact) return exact;

  const prefix = targetLang.split("-")[0].toLowerCase();
  const byPrefix = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith(prefix));
  if (byPrefix) return byPrefix;

  // Fallback for Marathi/Punjabi -> Hindi voice if device lacks mr-IN/pa-IN
  if (prefix === "mr" || prefix === "pa") {
    const hiVoice = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("hi"));
    if (hiVoice) return hiVoice;
  }
  return voices.find((v) => v.lang && v.lang.toLowerCase().includes("in")) || voices[0];
}

export function speakText(text, lang = "hi-IN", { onEnd, onStart } = {}) {
  if (muted || !text || !("speechSynthesis" in window)) {
    speaking = false;
    if (onEnd) onEnd();
    return;
  }

  window.speechSynthesis.cancel();
  if (safetyTimer) {
    clearTimeout(safetyTimer);
    safetyTimer = null;
  }
  speaking = true;
  let settled = false;
  const finish = () => {
    if (settled) return;
    settled = true;
    if (safetyTimer) {
      clearTimeout(safetyTimer);
      safetyTimer = null;
    }
    speaking = false;
    if (onEnd) onEnd();
  };

  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = lang;
  utter.rate = 0.97;

  const voice = pickVoice(lang);
  if (voice) {
    utter.voice = voice;
    utter.lang = voice.lang;
  }

  utter.onstart = () => {
    speaking = true;
    if (onStart) onStart();
  };
  utter.onend = finish;
  utter.onerror = finish;

  window.speechSynthesis.speak(utter);

  const fallbackMs = Math.max(4500, text.length * 120);
  const checkFallback = () => {
    safetyTimer = null;
    if (settled) return;
    if (!window.speechSynthesis.speaking) {
      finish();
    } else {
      safetyTimer = setTimeout(checkFallback, 1000);
    }
  };
  safetyTimer = setTimeout(checkFallback, fallbackMs);
}

// Pre-warm voices list on browsers that populate asynchronously
if ("speechSynthesis" in window) {
  window.speechSynthesis.getVoices();
  window.speechSynthesis.onvoiceschanged = () => {
    window.speechSynthesis.getVoices();
  };
}
