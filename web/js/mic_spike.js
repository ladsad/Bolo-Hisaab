const SpeechRecognition =
  window.SpeechRecognition || window.webkitSpeechRecognition;

const micBtn = document.getElementById("mic-btn");
const micLabel = document.getElementById("mic-label");
const micStatus = document.getElementById("mic-status");
const liveTranscript = document.getElementById("live-transcript");
const langSelect = document.getElementById("lang-select");
const logList = document.getElementById("log-list");
const copyLogBtn = document.getElementById("copy-log");
const clearLogBtn = document.getElementById("clear-log");
const ttsInfo = document.getElementById("tts-info");
const healthPill = document.getElementById("health-pill");
const staffList = document.getElementById("staff-list");

const captured = [];
let recognition = null;
let listening = false;

async function initBackendInfo() {
  try {
    const [hRes, sRes] = await Promise.all([
      fetch("/api/health"),
      fetch("/api/staff"),
    ]);
    const health = await hRes.json();
    healthPill.textContent = health.wispr_configured
      ? "API OK · Wispr On"
      : "API OK · Browser Voice";
    healthPill.classList.add("ok");

    const staff = await sRes.json();
    staffList.innerHTML = staff
      .map(
        (s) => `
        <div class="staff-row">
          <span><strong>${s.name}</strong> (${s.role}, ${s.worker_lang})</span>
          <span>₹${Number(s.monthly_salary).toLocaleString("en-IN")}/mo</span>
        </div>`
      )
      .join("");
  } catch (err) {
    healthPill.textContent = "API Unreachable";
    staffList.textContent = String(err);
  }
}

function renderLogs() {
  if (!captured.length) {
    logList.innerHTML = `<p class="hint">No utterances captured yet.</p>`;
    return;
  }
  logList.innerHTML = captured
    .map(
      (item, idx) => `
      <div class="log-item">
        <div class="log-meta">#${idx + 1} · ${item.lang} · conf=${item.confidence} · ${item.ua_short}</div>
        <div>${item.transcript}</div>
      </div>`
    )
    .join("");
}

function shortUA() {
  const ua = navigator.userAgent;
  if (/iPhone|iPad/i.test(ua)) return "iOS Safari";
  if (/Android/i.test(ua)) return "Android";
  if (/Edg/i.test(ua)) return "Edge";
  if (/Chrome/i.test(ua)) return "Chrome";
  if (/Safari/i.test(ua)) return "Safari";
  return "Browser";
}

function startStopMic() {
  if (!SpeechRecognition) {
    micStatus.textContent =
      "Web Speech API not supported in this browser. Use Chrome or Safari.";
    return;
  }
  if (listening && recognition) {
    recognition.stop();
    return;
  }

  recognition = new SpeechRecognition();
  recognition.lang = langSelect.value;
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;

  let finalText = "";
  let finalConf = null;

  recognition.onstart = () => {
    listening = true;
    micBtn.classList.add("listening");
    micLabel.textContent = "Listening…";
    micStatus.textContent = `Speak now (${langSelect.value})`;
    liveTranscript.textContent = "…";
  };

  recognition.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const res = event.results[i];
      if (res.isFinal) {
        finalText += res[0].transcript;
        finalConf =
          typeof res[0].confidence === "number"
            ? Number(res[0].confidence.toFixed(2))
            : "n/a";
      } else {
        interim += res[0].transcript;
      }
    }
    liveTranscript.textContent = (finalText || interim || "—").trim();
  };

  recognition.onerror = (event) => {
    micStatus.textContent = `Speech error: ${event.error}`;
  };

  recognition.onend = () => {
    listening = false;
    micBtn.classList.remove("listening");
    micLabel.textContent = "Tap to Speak";
    const cleaned = finalText.trim();
    if (cleaned) {
      captured.unshift({
        lang: langSelect.value,
        transcript: cleaned,
        confidence: finalConf ?? "n/a",
        ua_short: shortUA(),
        ts: new Date().toISOString(),
      });
      renderLogs();
      micStatus.textContent = "Captured! Tap again for next sentence.";
    } else if (!micStatus.textContent.startsWith("Speech error")) {
      micStatus.textContent = "Awaaz saaf nahi aayi, dobara boliye.";
    }
  };

  recognition.start();
}

function speakSample(text, lang) {
  if (!("speechSynthesis" in window)) {
    ttsInfo.textContent = "Browser speechSynthesis not available.";
    return;
  }
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = lang;
  const voices = window.speechSynthesis.getVoices();
  const match = voices.find((v) =>
    v.lang.toLowerCase().startsWith(lang.split("-")[0].toLowerCase())
  );
  if (match) {
    utter.voice = match;
    ttsInfo.textContent = `Playing with voice: ${match.name} (${match.lang})`;
  } else {
    ttsInfo.textContent = `Playing with default voice for ${lang} (voices loaded: ${voices.length})`;
  }
  window.speechSynthesis.speak(utter);
}

micBtn.addEventListener("click", startStopMic);

document.getElementById("tts-hi").addEventListener("click", () => {
  speakSample(
    "Ramesh, poore din ki chhutti, kal 27 November. Sahi hai?",
    "hi-IN"
  );
});

document.getElementById("tts-mr").addEventListener("click", () => {
  speakSample(
    "Namaskar Sunita tai, don hazar rupaye advance nond jhala ahe.",
    "mr-IN"
  );
});

document.getElementById("tts-en").addEventListener("click", () => {
  speakSample(
    "Ramesh, full day leave recorded. 800 rupees deducted. Net payable 23,200.",
    "en-IN"
  );
});

copyLogBtn.addEventListener("click", async () => {
  const payload = JSON.stringify(captured, null, 2);
  try {
    await navigator.clipboard.writeText(payload);
    micStatus.textContent = "Copied ASR log JSON to clipboard.";
  } catch {
    micStatus.textContent = "Copy failed — select from console.";
    console.log(payload);
  }
});

clearLogBtn.addEventListener("click", () => {
  captured.length = 0;
  renderLogs();
});

if ("speechSynthesis" in window) {
  window.speechSynthesis.onvoiceschanged = () => {
    const count = window.speechSynthesis.getVoices().length;
    if (count && !ttsInfo.textContent) {
      ttsInfo.textContent = `${count} browser TTS voices detected.`;
    }
  };
}

renderLogs();
initBackendInfo();
