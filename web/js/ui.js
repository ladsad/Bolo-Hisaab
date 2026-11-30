import { speakText, stopSpeaking } from "./tts.js";

function fmtInr(num) {
  return `₹${Number(num || 0).toLocaleString("en-IN")}`;
}

function entryTypeLabel(type) {
  if (type === "full_leave") return "Puri Chhutti";
  if (type === "half_leave") return "Aadhi Chhutti";
  return "Advance";
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function breakdownMarkup(bd) {
  const leaveClass = bd.leave_deduction > 0 ? "amt-deduct" : "";
  const advCutClass = bd.advance_recovery > 0 ? "amt-deduct" : "";
  const carryClass = bd.advance_carry_forward > 0 ? "amt-deduct" : "";
  const openingRow =
    bd.opening_advance_balance > 0
      ? `<div class="kv-row"><span>Pichla Baaki</span><strong class="amt-advance">${fmtInr(bd.opening_advance_balance)}</strong></div>`
      : "";
  return `
    <div class="card">
      <h3 class="card-title">${escapeHtml(bd.staff_name)} (${escapeHtml(bd.role)}) · ${escapeHtml(bd.month)}</h3>
      <div class="kv-row"><span>Mahine ki Pagar (${bd.days_in_month} din)</span><strong>${fmtInr(bd.monthly_salary)}</strong></div>
      <div class="kv-row"><span>Chhutti Katauti (${bd.total_leave_days} din)</span><strong class="${leaveClass}">${bd.leave_deduction > 0 ? `-${fmtInr(bd.leave_deduction)}` : fmtInr(0)}</strong></div>
      ${openingRow}
      <div class="kv-row"><span>Advance Katauti</span><strong class="${advCutClass}">${bd.advance_recovery > 0 ? `-${fmtInr(bd.advance_recovery)}` : fmtInr(0)}</strong></div>
      <div class="kv-row"><span>Agle Mahine Baaki</span><strong class="${carryClass}">${fmtInr(bd.advance_carry_forward)}</strong></div>
      <div class="kv-row total"><span>Dena Baaki</span><span class="amt-payable">${fmtInr(bd.net_payable)}</span></div>
    </div>
  `;
}

export function renderCard(container, card, onQuickCommand) {
  if (!card || !card.type) {
    container.innerHTML = "";
    return;
  }

  if (card.type === "confirm") {
    const itemsHtml = (card.items || [])
      .map(
        (it) => `
      <div class="confirm-item">
        <div class="kv-row"><span>Staff</span><strong>${escapeHtml(it.staff_name)}</strong></div>
        <div class="kv-row"><span>Entry</span><strong>${escapeHtml(entryTypeLabel(it.entry_type))}</strong></div>
        <div class="kv-row"><span>Date</span><strong>${escapeHtml(it.date_label)}${it.date_inferred_today ? ' <span class="badge-tag">assumed today</span>' : ""}</strong></div>
        <div class="kv-row"><span>${it.entry_type === "advance" ? "Advance rakam" : "Katauti"}</span><strong class="amt-deduct">${fmtInr(it.amount)}</strong></div>
      </div>
    `
      )
      .join("");

    container.innerHTML = `
      <div class="card confirm-card">
        <h3 class="card-title">Confirm before saving</h3>
        ${itemsHtml}
        <div class="action-row">
          <button type="button" class="primary-btn" data-cmd="Haan">✓ Haan, Sahi Hai</button>
          <button type="button" class="secondary-btn" data-cmd="Nahi">✕ Nahi, Galat Hai</button>
        </div>
      </div>
    `;
  } else if (card.type === "confirm_large_advance") {
    container.innerHTML = `
      <div class="card danger-card">
        <h3 class="card-title">⚠️ Large Advance Guardrail</h3>
        <p style="margin:0 0 10px">
          <strong>${escapeHtml(card.staff_name || "Staff")}</strong> · <strong>${fmtInr(card.amount)}</strong> exceeds ₹5,000 or 50% of monthly salary. Speak or tap again to confirm.
        </p>
        <div class="action-row">
          <button type="button" class="danger-btn" data-cmd="Haan">✓ Pakka Haan</button>
          <button type="button" class="secondary-btn" data-cmd="Nahi">Cancel</button>
        </div>
      </div>
    `;
  } else if (card.type === "disambiguate") {
    const btns = (card.options || [])
      .map((opt) => `<button type="button" class="primary-btn" data-cmd="${escapeHtml(opt)}">${escapeHtml(opt)}</button>`)
      .join("");
    container.innerHTML = `
      <div class="card confirm-card">
        <h3 class="card-title">Which staff member?</h3>
        <div class="action-row">${btns}</div>
      </div>
    `;
  } else if (card.type === "confirm_add_staff") {
    container.innerHTML = `
      <div class="card confirm-card">
        <h3 class="card-title">Add new staff: ${escapeHtml(card.unknown_name)}?</h3>
        <div class="action-row">
          <button type="button" class="primary-btn" data-cmd="Haan">Haan, Jodo</button>
          <button type="button" class="secondary-btn" data-cmd="Nahi">Nahi</button>
        </div>
      </div>
    `;
  } else if (card.type === "confirm_undo") {
    const e = card.entry || {};
    container.innerHTML = `
      <div class="card danger-card">
        <h3 class="card-title">Undo last entry?</h3>
        <div class="confirm-item">
          <div class="kv-row"><span>Staff</span><strong>${escapeHtml(e.staff_name)}</strong></div>
          <div class="kv-row"><span>Entry</span><strong>${escapeHtml(entryTypeLabel(e.entry_type))} (${fmtInr(e.amount)})</strong></div>
          <div class="kv-row"><span>Date</span><strong>${escapeHtml(card.date_label || e.entry_date)}</strong></div>
        </div>
        <div class="action-row">
          <button type="button" class="danger-btn" data-cmd="Haan">✓ Haan, Hata Do</button>
          <button type="button" class="secondary-btn" data-cmd="Nahi">Cancel</button>
        </div>
      </div>
    `;
  } else if (card.type === "breakdown") {
    container.innerHTML = (card.breakdowns || []).map(breakdownMarkup).join("");
  } else if (card.type === "summary_single" && card.breakdown) {
    container.innerHTML = breakdownMarkup(card.breakdown);
  } else if (card.type === "summary_all") {
    container.innerHTML = (card.breakdowns || []).map(breakdownMarkup).join("");
  } else if (card.type === "undo_done") {
    const bds = (card.breakdowns || []).map(breakdownMarkup).join("");
    container.innerHTML = bds || `<div class="card"><p style="margin:0">Last entry undone.</p></div>`;
  } else if (card.type === "ask_field" && card.options) {
    const btns = card.options
      .map((opt) => `<button type="button" class="primary-btn" data-cmd="${escapeHtml(opt)}">${escapeHtml(opt)}</button>`)
      .join("");
    container.innerHTML = `<div class="card confirm-card"><h3 class="card-title">Select option</h3><div class="action-row">${btns}</div></div>`;
  } else if (card.type === "duplicate_leave") {
    container.innerHTML = `
      <div class="card danger-card">
        <h3 class="card-title">⚠️ Leave already recorded</h3>
        <p style="margin:0 0 10px">
          <strong>${escapeHtml(card.staff_name || "Staff")}</strong> already has a
          <strong>${escapeHtml(entryTypeLabel(card.existing_type))}</strong> on
          <strong>${escapeHtml(card.date_label || card.entry_date)}</strong>.
        </p>
        <button type="button" class="secondary-btn full-width" data-cmd="Last wala hata do">Undo Last Entry</button>
      </div>
    `;
  } else if (card.type === "correct_field") {
    container.innerHTML = `
      <div class="card confirm-card">
        <h3 class="card-title">Speak the corrected detail</h3>
        <p style="margin:0 0 8px">Say just what changed (e.g., “1500”, “parso”, “aadhe din”, or “Sunil”).</p>
        <button type="button" class="secondary-btn full-width" data-cmd="cancel">Cancel Entry</button>
      </div>
    `;
  } else {
    container.innerHTML = "";
  }

  container.querySelectorAll("[data-cmd]").forEach((btn) => {
    btn.addEventListener("click", () => onQuickCommand(btn.dataset.cmd));
  });
}

export function renderWorkerMessages(container, bundles, { onBeforeSpeak } = {}) {
  if (!bundles || !bundles.length) {
    container.classList.add("hidden");
    container.innerHTML = "";
    return;
  }

  container.classList.remove("hidden");
  container.innerHTML = "";

  bundles.forEach((bundle, idx) => {
    let activeLang = bundle.default_lang || "hi";
    const card = document.createElement("div");
    card.className = "worker-phone";
    card.style.marginBottom = idx < bundles.length - 1 ? "12px" : "0";

    const heights = [10, 18, 24, 14, 26, 20, 12, 24, 16, 26, 18, 12, 22, 16, 10, 20];
    const barsHtml = heights.map((h) => `<span style="height:${h}px"></span>`).join("");

    const renderInner = () => {
      const variant = bundle.variants[activeLang] || bundle.variants.hi;
      const langTabs = Object.values(bundle.variants)
        .map(
          (v) =>
            `<button type="button" class="wa-lang-btn ${v.lang === activeLang ? "active" : ""}" data-lang="${v.lang}">${escapeHtml(v.label)}</button>`
        )
        .join("");

      card.innerHTML = `
        <div class="wa-header">
          <div>
            <div class="wa-title">Worker’s Phone · ${escapeHtml(bundle.staff_name)}</div>
            <div class="wa-sub">WhatsApp Voice Note</div>
          </div>
        </div>
        <div class="wa-lang-tabs">${langTabs}</div>
        <div class="wa-body">
          <div class="wa-bubble">
            <div class="voice-note-player">
              <button type="button" class="play-vn-btn" aria-label="Play voice note">▶</button>
              <div class="waveform">${barsHtml}</div>
            </div>
            <p class="wa-transcript">${escapeHtml(variant.text)}</p>
            <div class="wa-send-row">
              <button type="button" class="wa-send-btn full-width">Send Voice Note</button>
            </div>
          </div>
        </div>
      `;

      card.querySelectorAll(".wa-lang-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          stopSpeaking();
          activeLang = btn.dataset.lang;
          renderInner();
        });
      });

      const playBtn = card.querySelector(".play-vn-btn");
      const wave = card.querySelector(".waveform");
      let playing = false;

      playBtn.addEventListener("click", () => {
        if (playing) {
          stopSpeaking();
          playing = false;
          playBtn.textContent = "▶";
          wave.classList.remove("playing");
          return;
        }
        if (onBeforeSpeak) onBeforeSpeak();
        playing = true;
        playBtn.textContent = "■";
        wave.classList.add("playing");
        speakText(variant.text, variant.tts_lang, {
          onEnd: () => {
            playing = false;
            playBtn.textContent = "▶";
            wave.classList.remove("playing");
          },
        });
      });

      const sendBtn = card.querySelector(".wa-send-btn");
      sendBtn.addEventListener("click", () => {
        sendBtn.classList.add("sent");
        sendBtn.textContent = `✓✓ Sent to ${bundle.staff_name} (Demo)`;
        sendBtn.disabled = true;
      });
    };

    renderInner();
    container.appendChild(card);
  });
}

export function renderStaffTab(container, breakdowns) {
  if (!breakdowns || !breakdowns.length) {
    container.innerHTML = `<p style="color:#666">No staff loaded.</p>`;
    return;
  }
  container.innerHTML = breakdowns
    .map((b) => {
      const parts = [
        `Pagar ${fmtInr(b.monthly_salary)}`,
        `${b.total_leave_days} din chhutti`,
      ];
      if (b.opening_advance_balance > 0) {
        parts.push(`<span class="amt-advance">Pichla Baaki ${fmtInr(b.opening_advance_balance)}</span>`);
      }
      if (b.advance_recovery > 0) {
        parts.push(`<span class="amt-deduct">Adv Katauti -${fmtInr(b.advance_recovery)}</span>`);
      }
      if (b.advance_carry_forward > 0) {
        parts.push(`<span class="amt-deduct">Agle Mahine Baaki ${fmtInr(b.advance_carry_forward)}</span>`);
      }
      return `
    <div class="staff-row">
      <div>
        <div class="staff-name">${escapeHtml(b.staff_name)} <span class="badge-tag">${escapeHtml(b.role)}</span></div>
        <div class="staff-meta">${parts.join(" · ")}</div>
      </div>
      <div class="staff-pay">
        <div class="staff-net amt-payable">${fmtInr(b.net_payable)}</div>
        <div class="staff-meta">Dena Baaki</div>
      </div>
    </div>
  `;
    })
    .join("");
}

export function renderEntriesTab(container, entries) {
  if (!entries || !entries.length) {
    container.innerHTML = `<p style="color:#666;padding:8px">Abhi koi entry nahi hai. Bolo ya Likho tab se shuru karein.</p>`;
    return;
  }
  container.innerHTML = entries
    .map((e) => {
      const isAdvance = e.entry_type === "advance";
      const amtClass = isAdvance ? "amt-advance" : "amt-deduct";
      const amtDisplay = isAdvance ? fmtInr(e.amount) : `-${fmtInr(e.amount)}`;
      return `
    <div class="entry-row ${e.undone ? "undone" : ""}">
      <div class="entry-head">
        <span>${escapeHtml(e.staff_name)} · ${escapeHtml(entryTypeLabel(e.entry_type))}</span>
        <span class="${amtClass}">${amtDisplay}</span>
      </div>
      <div class="staff-meta">${escapeHtml(e.entry_date)}${e.undone ? " · UNDONE" : ""}</div>
      <p class="entry-raw">“${escapeHtml(e.raw_transcript)}”</p>
    </div>
  `;
    })
    .join("");
}
