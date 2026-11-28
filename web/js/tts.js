let muted = false;

export function isMuted() {
  return muted;
}

export function toggleMute() {
  muted = !muted;
  if (muted && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  return muted;
}

export function stopSpeaking() {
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

  // Fallback for Marathi -> Hindi voice if device lacks mr-IN
  if (prefix === "mr") {
    const hiVoice = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("hi"));
    if (hiVoice) return hiVoice;
  }
  return voices.find((v) => v.lang && v.lang.toLowerCase().includes("in")) || voices[0];
}

export function speakText(text, lang = "hi-IN", { onEnd, onStart } = {}) {
  if (muted || !text || !("speechSynthesis" in window)) {
    if (onEnd) onEnd();
    return;
  }

  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = lang;
  utter.rate = 0.97;

  const voice = pickVoice(lang);
  if (voice) {
    utter.voice = voice;
    utter.lang = voice.lang;
  }

  utter.onstart = () => {
    if (onStart) onStart();
  };
  utter.onend = () => {
    if (onEnd) onEnd();
  };
  utter.onerror = () => {
    if (onEnd) onEnd();
  };

  window.speechSynthesis.speak(utter);
}

// Pre-warm voices list on browsers that populate asynchronously
if ("speechSynthesis" in window) {
  window.speechSynthesis.getVoices();
  window.speechSynthesis.onvoiceschanged = () => {
    window.speechSynthesis.getVoices();
  };
}
