const SILENCE_MS = 2800;

export class VoiceRecognizer {
  constructor({ onInterim, onFinal, onStart, onEnd, onError }) {
    this.onInterim = onInterim;
    this.onFinal = onFinal;
    this.onStart = onStart;
    this.onEnd = onEnd;
    this.onError = onError;

    this.lang = "hi-IN";
    this.listening = false;
    this.recognition = null;
    this.silenceTimer = null;
    this.finalBuffer = "";
    this.latestInterim = "";
    this.delivered = false;
    this._isAuto = false;
    this._manualStop = false;

    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    this.supported = Boolean(SR);
    this.SR = SR || null;
  }

  setLang(lang) {
    this.lang = lang;
  }

  _clearSilenceTimer() {
    if (this.silenceTimer) {
      clearTimeout(this.silenceTimer);
      this.silenceTimer = null;
    }
  }

  _resetSilenceTimer() {
    this._clearSilenceTimer();
    this.silenceTimer = setTimeout(() => {
      if (this.listening) {
        this.stop();
      }
    }, SILENCE_MS);
  }

  start({ isAuto = false } = {}) {
    if (!this.supported) {
      if (this.onError) this.onError("unsupported", { isAuto });
      return false;
    }
    if (this.listening) {
      this.stop();
      return false;
    }

    this.finalBuffer = "";
    this.latestInterim = "";
    this.delivered = false;
    this._isAuto = Boolean(isAuto);
    this._manualStop = false;

    const rec = new this.SR();
    rec.lang = this.lang;
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    rec.onstart = () => {
      this.listening = true;
      this._resetSilenceTimer();
      if (this.onStart) this.onStart();
    };

    rec.onresult = (event) => {
      this._resetSilenceTimer();
      let finalChunk = "";
      let interimChunk = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const res = event.results[i];
        const text = res[0]?.transcript || "";
        if (res.isFinal) {
          finalChunk += `${text} `;
        } else {
          interimChunk += text;
        }
      }
      if (finalChunk) {
        this.finalBuffer = `${this.finalBuffer} ${finalChunk}`.trim();
      }
      this.latestInterim = interimChunk.trim();
      const combined = `${this.finalBuffer} ${this.latestInterim}`.trim();
      if (this.onInterim) this.onInterim(combined);
    };

    rec.onerror = (event) => {
      this._clearSilenceTimer();
      this.listening = false;
      const errCode = event.error || "speech-error";
      if (errCode === "aborted" && this._manualStop) {
        return;
      }
      if (this.onError) this.onError(errCode, { isAuto: this._isAuto });
    };

    rec.onend = () => {
      this._clearSilenceTimer();
      this.listening = false;
      if (this.onEnd) this.onEnd();
      if (!this.delivered) {
        this.delivered = true;
        const transcript = `${this.finalBuffer} ${this.latestInterim}`.trim();
        if (this.onFinal) this.onFinal(transcript);
      }
    };

    this.recognition = rec;
    try {
      rec.start();
      return true;
    } catch (err) {
      this.listening = false;
      if (this.onError) this.onError(err?.name || "start-failed", { isAuto: this._isAuto });
      return false;
    }
  }

  stop() {
    this._clearSilenceTimer();
    this._manualStop = true;
    if (this.recognition && this.listening) {
      try {
        this.recognition.stop();
      } catch {
        this.listening = false;
      }
    }
  }
}
