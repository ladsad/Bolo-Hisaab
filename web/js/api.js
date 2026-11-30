const CLIENT_LEDGER_KEY = "bolo_hisaab_client_ledger_v1";

export function localTodayISO() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function loadClientLedger() {
  try {
    const raw = localStorage.getItem(CLIENT_LEDGER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveClientLedger(ledger) {
  if (!ledger) return;
  try {
    localStorage.setItem(CLIENT_LEDGER_KEY, JSON.stringify(ledger));
  } catch {
    // Ignore storage quota errors
  }
}

export function clearClientLedger() {
  try {
    localStorage.removeItem(CLIENT_LEDGER_KEY);
  } catch {
    // Ignore
  }
}

export async function fetchHealth() {
  const res = await fetch("/api/health");
  if (!res.ok) throw new Error("Health check failed");
  return res.json();
}

export async function fetchLedger(month, clientMode = false) {
  if (clientMode) {
    const existing = loadClientLedger();
    const res = await fetch("/api/ledger", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ month, ledger: existing }),
    });
    if (!res.ok) throw new Error("Failed to load ledger");
    const data = await res.json();
    if (data.ledger && !existing) {
      saveClientLedger(data.ledger);
    }
    return data;
  }
  const q = month ? `?month=${encodeURIComponent(month)}` : "";
  const res = await fetch(`/api/ledger${q}`);
  if (!res.ok) throw new Error("Failed to load ledger");
  return res.json();
}

export async function sendTurn({ utterance, source = "voice", pending = null, lang = "hi", clientMode = false }) {
  const body = {
    utterance,
    source,
    lang,
    today: localTodayISO(),
    pending,
  };
  if (clientMode) {
    body.ledger = loadClientLedger();
  }
  const res = await fetch("/api/turn", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`Turn failed (${res.status})`);
  const data = await res.json();
  if (clientMode && data.ledger) {
    saveClientLedger(data.ledger);
  }
  return data;
}

export async function resetDemo(clientMode = false) {
  if (clientMode) {
    clearClientLedger();
  }
  const res = await fetch("/api/reset", { method: "POST" });
  if (!res.ok) throw new Error("Reset failed");
  const data = await res.json();
  if (clientMode && data.ledger) {
    saveClientLedger(data.ledger);
  }
  return data;
}
