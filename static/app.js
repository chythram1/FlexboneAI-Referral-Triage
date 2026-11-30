import * as pdfjsLib from "/static/vendor/pdf.min.mjs";
pdfjsLib.GlobalWorkerOptions.workerSrc = "/static/vendor/pdf.worker.min.mjs";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const URG = { emergent: 3, urgent: 2, routine: 1 };
const DEST_LABEL = { ED: "Emergency dept", Blue: "Blue Clinic", Red: "Red Clinic", Green: "Green Clinic", Referrer: "Back to referrer" };
const FLAG_NAME = {
  wrong_patient: "Another patient's page", conflict: "Conflicting information", stale: "Out of date",
  missing: "Missing", inconsistent: "Doesn't add up", unreadable: "Unreadable page", unverified: "Unverified model output",
  unconfirmed_page: "Unconfirmed page",
};
const SEV_NAME = { high: "Must resolve", medium: "Check", low: "Note" };

// simple line icons, drawn in currentColor
const ICON_PATHS = {
  overview: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 21V9"/>',
  flag: '<path d="M10.3 4.2 2.6 18a2 2 0 0 0 1.7 3h15.4a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
  pages: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  evidence: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
  chev: '<path d="m9 6 6 6-6 6"/>',
  ED: '<path d="M12 5v14M5 12h14"/>',
  Blue: '<path d="M3 12h4l2-5 4 10 2-5h6"/>',
  Red: '<path d="M8 3c-2 2-2 5 0 7l6 6c2 2 5 2 7 0M3 8c2-2 5-2 7 0"/>',
  Green: '<path d="M9.5 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 5 1V5a2.5 2.5 0 0 0-2-1z"/><path d="M14.5 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-5 1"/>',
  Referrer: '<path d="M9 14 4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>',
  out: '<circle cx="12" cy="12" r="9"/><path d="m5.6 5.6 12.8 12.8"/>',
  notes: '<path d="M4 4h16v12l-4 4H4z"/><path d="M16 20v-4h4M8 9h8M8 13h5"/>',
  annotations: '<path d="m9 11-6 6v3h9l3-3"/><path d="m22 12-4.6 4.6a2 2 0 0 1-2.8 0l-5.2-5.2a2 2 0 0 1 0-2.8L14 4"/>',
};
const icon = (k) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICON_PATHS[k] || ICON_PATHS.overview}</svg>`;
const VIEWS = [["overview", "Overview"], ["flags", "Flags"], ["pages", "Packet pages"], ["evidence", "Evidence"], ["notes", "Notes"], ["annotations", "Annotations"]];

const state = { list: [], current: null, open: null, view: "overview", data: null, factById: {}, pdf: null, page: null, quote: null, textMode: false, factFilter: "used",
  notes: { notes: [], annotations: [] }, pending: null, editing: null };

function meter(u, big) {
  const n = URG[u] || 0;
  return `<span class="meter${big ? " big" : ""}" aria-hidden="true">${[1, 2, 3].map((i) => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</span>`;
}
const cap = (u) => (u ? u[0].toUpperCase() + u.slice(1) : "");
function chip(dest, label) { return `<span class="chip ${dest}">${esc(label || DEST_LABEL[dest] || dest)}</span>`; }
function pg(n, quote) {
  return `<button type="button" class="pg" data-page="${n}" data-quote="${esc(quote || "")}" aria-label="Open page ${n}">p${n}</button>`;
}

// ---------------- sidebar: one expandable tab per patient ----------------
function renderQueue() {
  $("#queue-list").innerHTML = state.list.map((p) => {
    if (p.error) return `<div class="ptab"><div class="ptab-btn"><span class="ptab-name">${esc(p.filename)}</span><span class="ptab-meta">Could not read: ${esc(p.error)}</span></div></div>`;
    const pt = p.patient || {};
    const fc = p.flag_counts || {};
    const total = (fc.high || 0) + (fc.medium || 0) + (fc.low || 0);
    const open = p.id === state.open;
    return `<div class="ptab ${open ? "open" : ""}" data-tab="${esc(p.id)}">
      <button type="button" class="ptab-btn" data-id="${esc(p.id)}" aria-expanded="${open}" aria-current="${p.id === state.current}">
        <span class="ptab-name">${esc(pt.name || p.filename)}</span>
        <span class="chev">${icon("chev")}</span>
        <span class="ptab-meta">${p.urgency ? `${meter(p.urgency)} ${esc(cap(p.urgency))}` : "Not placed"}
          <span class="dots">${p.routes.map((r) => `<span class="dot ${r.dest}" title="${esc(DEST_LABEL[r.dest])}"></span>`).join("")}</span>
          <span>${esc(p.routes.map((r) => DEST_LABEL[r.dest]).join(", "))}</span></span>
        ${fc.high ? `<span class="ptab-flag">${fc.high} must-resolve flag${fc.high > 1 ? "s" : ""}</span>` : ""}
      </button>
      <div class="ptab-sub"><div>
        ${VIEWS.map(([v, label]) => `<button type="button" class="subtab" data-pid="${esc(p.id)}" data-view="${v}" aria-current="${open && state.view === v}">
          ${icon(v === "flags" ? "flag" : v)} ${esc(label)}${v === "flags" && total ? `<span class="count">${total}</span>` : ""}${v === "notes" || v === "annotations" ? `<span class="count" data-count="${v}" hidden></span>` : ""}</button>`).join("")}
      </div></div>
    </div>`;
  }).join("");
  document.querySelectorAll(".ptab-btn[data-id]").forEach((b) => b.addEventListener("click", () => {
    const id = b.dataset.id;
    if (id === state.current) { state.open = state.open === id ? null : id; syncTabs(); return; }
    state.view = "overview";
    select(id);
  }));
  document.querySelectorAll(".subtab").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.pid !== state.current) { state.view = b.dataset.view; select(b.dataset.pid); return; }
    setView(b.dataset.view);
  }));
}
// toggle classes instead of re-rendering, so the open/close animation plays
function syncTabs() {
  document.querySelectorAll(".ptab[data-tab]").forEach((t) => {
    const id = t.dataset.tab, open = id === state.open;
    t.classList.toggle("open", open);
    t.querySelector(".ptab-btn").setAttribute("aria-expanded", String(open));
    t.querySelector(".ptab-btn").setAttribute("aria-current", String(id === state.current));
    t.querySelectorAll(".subtab").forEach((s) => s.setAttribute("aria-current", String(open && s.dataset.view === state.view)));
    t.querySelectorAll("[data-count]").forEach((c) => {
      const n = id === state.current ? state.notes[c.dataset.count].length : 0;
      c.textContent = n; c.hidden = !n;
    });
  });
}
function setView(v) {
  state.view = v;
  syncTabs();
  renderDetail(true);
  $("#detail").scrollTop = 0;
}

async function loadQueue(selectId) {
  const [st, list] = await Promise.all([fetch("/api/status").then((r) => r.json()), fetch("/api/packets").then((r) => r.json())]);
  $("#status").textContent = st.llm ? `Facts found by keyword matching + Groq (${st.model})` : "Facts found by keyword matching. Add a Groq key to also use the model.";
  state.list = list;
  renderQueue();
  const want = selectId || state.current || (list[0] && list[0].id);
  if (want) select(want);
}

async function select(id, rerun = false) {
  state.current = id;
  state.open = id;
  syncTabs();
  $("#detail").innerHTML = `<div class="card"><p class="empty">${rerun ? "Re-running extraction…" : "Loading…"}</p></div>`;
  const res = await fetch(`/api/packets/${encodeURIComponent(id)}${rerun ? "/rerun" : ""}`, { method: rerun ? "POST" : "GET" });
  if (!res.ok) { $("#detail").innerHTML = `<div class="card"><p class="empty">Could not load this packet.</p></div>`; return; }
  const data = await res.json();
  state.data = data;
  state.factById = Object.fromEntries(data.facts.map((f) => [f.id, f]));
  const [pdf, notes] = await Promise.all([
    pdfjsLib.getDocument(`/api/packets/${encodeURIComponent(id)}/pdf`).promise,
    fetch(`/api/packets/${encodeURIComponent(id)}/notes`).then((r) => (r.ok ? r.json() : { notes: [], annotations: [] })),
  ]);
  if (state.current !== id) return;
  state.pdf = pdf;
  state.notes = notes;
  state.editing = null;
  syncTabs();
  renderDetail(true);
  $("#detail").scrollTop = 0;
  const firstIds = data.decision.routes[0]?.reasons[0]?.facts || [];
  const f = bestFact(firstIds.map((id) => state.factById[id]).filter(Boolean));
  showPage(f ? f.page : 1, f ? f.quote : null);
}

// ---------------- detail ----------------
function usedFactIds(d) {
  const s = new Set();
  d.routes.forEach((r) => r.reasons.forEach((x) => x.facts.forEach((id) => s.add(id))));
  d.rules_fired.forEach((x) => x.facts.forEach((id) => s.add(id)));
  return s;
}

const CAT_RANK = { red_flag: 0, finding: 1, symptom: 2, diagnosis: 3, risk: 4, medication: 5 };
function bestFact(fs) {
  return [...fs].sort((a, b) => (CAT_RANK[a.category] ?? 9) - (CAT_RANK[b.category] ?? 9) || (a.page_type === "referral_letter") - (b.page_type === "referral_letter") || String(b.doc_date).localeCompare(String(a.doc_date)))[0];
}
function factLinks(ids) {
  // one button per page, opening the most telling quote on that page
  const byPage = new Map();
  ids.map((id) => state.factById[id]).filter(Boolean).forEach((f) => {
    if (!byPage.has(f.page)) byPage.set(f.page, []);
    byPage.get(f.page).push(f);
  });
  return [...byPage.keys()].sort((a, b) => a - b).map((n) => { const f = bestFact(byPage.get(n)); return pg(f.page, f.quote); }).join("");
}
const head = (title, aside = "", live = true) =>
  `<header class="card-head">${live ? `<span class="live"></span>` : ""}<h2>${esc(title)}</h2>${aside ? `<span class="aside">${aside}</span>` : ""}</header>`;

function renderDetail(animate) {
  const { data } = state;
  if (!data) return;
  const d = data.decision;
  const pt = d.patient || {};
  const used = usedFactIds(d);
  const stalePages = new Set(d.flags.filter((f) => f.type === "stale" && f.pages.length).map((f) => f.pages[0]));
  const viewName = VIEWS.find(([v]) => v === state.view)?.[1] || "Overview";
  $("#crumb").textContent = `${pt.name || data.filename}  /  ${viewName}`;

  const age = [pt.age != null ? `${pt.age} years` : null, pt.sex, pt.dob ? `DOB ${pt.dob}` : null, pt.mrn ? `MRN ${pt.mrn}` : null].filter(Boolean);
  const patientHead = `
    <span class="eyebrow">${esc(viewName)}</span>
    <div class="phead">
      <div><h1 class="ptitle">${esc(pt.name || data.filename)}</h1>
        <div class="psub">${age.map((a) => `<span>${esc(a)}</span>`).join("")}</div></div>
      <button class="btn" id="rerun" type="button">Re-run</button>
    </div>
    <div class="pfrom"><span>Referred by <b>${esc(d.referrer || "unknown sender")}</b></span><span>Faxed <b>${esc(d.fax_datetime || "unknown")}</b></span><span>File <b>${esc(data.filename)}</b></span></div>`;

  let body = "";
  if (state.view === "overview") {
    const toolSays = d.urgency ? cap(d.urgency) : "Not placed";
    const toolNote = d.override ? "Raised above the referrer's priority" : d.urgency ? "Agrees with the referrer" : "";
    const high = d.flags.filter((f) => f.severity === "high").length;
    const stats = `<div class="stats">
      <div class="card stat ${d.urgency === "emergent" ? "alert" : ""}"><span>Tool says ${d.urgency ? meter(d.urgency, true) : ""}</span><b>${esc(toolSays)}</b>${toolNote ? `<small>${esc(toolNote)}</small>` : ""}</div>
      <div class="card stat"><span>Referrer marked</span><b>${esc(d.referrer_priority ? cap(d.referrer_priority) : "No priority")}</b></div>
      <div class="card stat"><span>Flags</span><b>${d.flags.length}</b><small>${high ? `${high} must resolve` : "None must resolve"}</small></div>
      <div class="card stat"><span>Confidence</span><b>${esc(cap(d.confidence))}</b></div>
    </div>`;

    const next = `<article class="card ${esc(d.next_step.action)}">${head("Next step")}
      <div class="ns"><div class="ns-title">${esc(d.next_step.title)}</div>
        <p class="ns-detail">${esc(d.next_step.detail)}</p>
        ${d.clinician_review && d.review_reasons.length ? `<p class="ns-why">Clinician review because: ${esc(d.review_reasons.join("; ").toLowerCase())}.</p>` : ""}
      </div></article>`;

    const routes = d.routes.length ? d.routes.map((r) => `
      <div class="row">
        <span class="ricon">${icon(r.dest)}</span>
        <div>
          <div class="rtitle">${chip(r.dest, r.name)}</div>
          ${r.reasons.map((x) => `<p class="reason">${esc(x.text)} ${factLinks(x.facts)}<span class="rule">${esc(x.rule)}, rubric item ${x.rubric_item}${x.source ? `, ${esc(x.source)}` : ""}</span></p>`).join("")}
          ${r.notes.map((n) => `<p class="note">${esc(n)}</p>`).join("")}
        </div>
        <span class="pill ${r.urgency}">${esc(cap(r.urgency))}</span>
      </div>`).join("") : `<p class="empty">No destination. This packet needs a person to read it.</p>`;
    const ruledOut = d.rules_fired.filter((r) => !r.urgency).map((r) => `
      <div class="row out">
        <span class="ricon">${icon("out")}</span>
        <div><div class="rtitle">${chip(r.dest)}</div>
          <p class="reason">${esc(r.text)} ${factLinks(r.facts)}<span class="rule">${esc(r.rule)}, rubric item ${r.rubric_item}${r.source ? `, ${esc(r.source)}` : ""}</span></p></div>
        <span class="pill out">Ruled out</span>
      </div>`).join("");

    body = `${stats}${next}<article class="card">${head("Where this patient goes", `${d.routes.length} destination${d.routes.length === 1 ? "" : "s"}`)}${routes}${ruledOut}</article>`;
  } else if (state.view === "flags") {
    const flags = d.flags.length ? d.flags.map((f) => `
      <div class="row">
        <span class="ricon">${icon("flag")}</span>
        <div><div class="rtitle">${esc(FLAG_NAME[f.type] || f.type)}${f.rubric_item ? `<span class="frub">rubric item ${f.rubric_item}</span>` : ""}</div>
          <p class="reason">${esc(f.message)} ${f.pages.map((n) => pg(n)).join("")}</p></div>
        <span class="pill ${f.severity}">${esc(SEV_NAME[f.severity])}</span>
      </div>`).join("") : `<p class="empty">Nothing missing, conflicting or out of date was found.</p>`;
    body = `<article class="card">${head("What the tool is unsure about", d.flags.length ? `${d.flags.length} flag${d.flags.length > 1 ? "s" : ""}` : "")}
      <p class="lede">Missing, conflicting and out-of-date information is flagged here instead of guessed.</p>${flags}</article>`;
  } else if (state.view === "pages") {
    const tiles = data.pages.map((p) => `
      <button type="button" class="ptile ${p.excluded ? "excluded" : ""} ${stalePages.has(p.num) ? "stale" : ""}" data-page="${p.num}"
        title="${esc(p.title)}${p.date ? ", " + esc(p.date) : ""}">
        <b>${p.num}</b><span>${esc(p.type_label)}</span><span>${esc(p.date || "")}</span>
      </button>`).join("");
    body = `<article class="card">${head("Packet pages", `${data.pages.length} pages`)}
      <div class="pmap">${tiles}</div>
      <p class="legend">Striped: another patient's page, excluded. Dashed: out of date, shown but not relied on.</p></article>`;
  } else if (state.view === "notes") {
    const list = [...state.notes.notes].reverse().map((n) => noteRow(n, "notes")).join("");
    body = `<article class="card">${head("Notes on this patient", state.notes.notes.length ? `${state.notes.notes.length} note${state.notes.notes.length > 1 ? "s" : ""}` : "")}
      <form class="compose" id="note-form">
        <label class="sr" for="note-text">New note</label>
        <textarea id="note-text" rows="3" placeholder="Add a note about this patient, like who you called or what you're waiting on"></textarea>
        <div class="compose-bar"><span class="hint">Saved on this computer. Press Ctrl or Cmd + Enter to save.</span><button class="btn btn-ink" type="submit">Save note</button></div>
      </form>
      ${list || `<p class="empty">No notes yet.</p>`}</article>`;
  } else if (state.view === "annotations") {
    const anns = [...state.notes.annotations].sort((a, b) => a.page - b.page || a.created.localeCompare(b.created));
    body = `<article class="card">${head("Annotations on the fax", anns.length ? `${anns.length} annotation${anns.length > 1 ? "s" : ""}` : "")}
      <p class="lede">Select any text on the fax page to the right, then choose Annotate to highlight it and add a note on that line.</p>
      ${anns.map((a) => noteRow(a, "annotations")).join("") || `<p class="empty">No annotations yet.</p>`}</article>`;
  } else {
    const facts = data.facts.filter((f) => {
      if (state.factFilter === "used") return used.has(f.id);
      if (state.factFilter === "absent") return f.negated;
      return true;
    });
    // which decision rules (and their guideline) used each fact
    const usedBy = {};
    d.rules_fired.forEach((r) => r.facts.forEach((id) => {
      (usedBy[id] = usedBy[id] || new Map()).set(r.rule, r.source || "");
    }));
    const rows = facts.map((f) => `
      <tr class="${used.has(f.id) ? "used" : ""} ${f.verified === false ? "unverified" : ""}">
        <td>${esc(f.label)}${f.negated ? " (explicitly absent)" : ""}${f.excluded ? " (excluded page)" : ""}</td>
        <td class="q">${esc(f.quote)}</td>
        <td>${pg(f.page, f.quote)}</td>
        <td class="when">${esc(f.event_date || f.doc_date || "undated")}${f.event_date_basis && f.event_date_basis !== "note date" ? `<br><span class="src">${esc(f.event_date_basis)}</span>` : ""}</td>
        <td class="usedby">${usedBy[f.id] ? [...usedBy[f.id]].map(([rule, src]) => `<b>${esc(rule)}</b><br><span>${esc(src)}</span>`).join("<br>") : `<span class="muted">Not used</span>`}</td>
      <td><span class="src">${f.source === "llm" ? (f.verified ? "Groq, quote checked" : "Groq, quote not found") : "Keyword match"}</span></td>
      </tr>`).join("");
    body = `<article class="card">${head("Evidence", `${data.facts.length} facts extracted`)}
      <div class="tabs">
        <button class="btn" type="button" data-filter="used" aria-pressed="${state.factFilter === "used"}">Used in the decision</button>
        <button class="btn" type="button" data-filter="absent" aria-pressed="${state.factFilter === "absent"}">Explicitly absent</button>
        <button class="btn" type="button" data-filter="all" aria-pressed="${state.factFilter === "all"}">All extracted facts (${data.facts.length})</button>
      </div>
      ${facts.length ? `<table class="facts"><thead><tr><th>Fact</th><th>Exact text</th><th>Page</th><th>When</th><th>Used by rule (guideline)</th><th>Found by</th></tr></thead><tbody>${rows}</tbody></table>`
        : `<p class="empty">No facts in this view.</p>`}
      <p class="legend">${esc(data.extractor_status)}</p></article>`;
  }

  const el = $("#detail");
  el.classList.remove("enter");
  el.innerHTML = patientHead + body;
  if (animate) { void el.offsetWidth; el.classList.add("enter"); }

  $("#rerun").addEventListener("click", () => select(data.id, true));
  const form = $("#note-form");
  if (form) {
    const ta = $("#note-text");
    form.addEventListener("submit", (e) => { e.preventDefault(); addNote(ta.value); });
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); addNote(ta.value); } });
  }
  if (state.editing) { const t = document.querySelector(`[data-edit-text="${state.editing}"]`); t?.focus(); t?.setSelectionRange(t.value.length, t.value.length); }
  document.querySelectorAll("[data-filter]").forEach((b) => b.addEventListener("click", () => { state.factFilter = b.dataset.filter; renderDetail(false); }));
  if (state.page) markActive(state.page, state.quote);
}

// ---------------- notes and annotations ----------------
function when(iso) {
  const d = new Date(iso);
  return isNaN(d) ? iso : d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}
function noteRow(item, kind) {
  const isAnn = kind === "annotations";
  const editing = state.editing === item.id;
  const text = editing
    ? `<textarea class="edit" data-edit-text="${item.id}" rows="3" placeholder="${isAnn ? "Add a note on this line" : ""}">${esc(item.text)}</textarea>
       <div class="row-actions"><button class="btn btn-ink" type="button" data-act="save" data-id="${item.id}">Save</button><button class="btn" type="button" data-act="cancel">Cancel</button></div>`
    : `${item.text ? `<p class="note-text">${esc(item.text)}</p>` : `<p class="note-text muted">No note yet.</p>`}
       <div class="row-actions"><button class="link" type="button" data-act="edit" data-id="${item.id}">${isAnn && !item.text ? "Add note" : "Edit"}</button><button class="link" type="button" data-act="delete" data-id="${item.id}">Delete</button></div>`;
  return `<div class="row note-row" data-item="${item.id}">
    <span class="ricon">${icon(kind)}</span>
    <div>
      ${isAnn ? `<div class="rtitle">Page ${item.page} <button type="button" class="pg" data-page="${item.page}" data-ann="${item.id}" aria-label="Open page ${item.page} at this annotation">p${item.page}</button></div>
        <blockquote class="aquote">${esc(item.quote)}</blockquote>` : ""}
      ${text}
    </div>
    <span class="stamp">${esc(when(item.updated || item.created))}${item.updated ? " (edited)" : ""}</span>
  </div>`;
}
async function api(path, method, body) {
  const res = await fetch(`/api/packets/${encodeURIComponent(state.current)}${path}`, {
    method, headers: body ? { "Content-Type": "application/json" } : undefined, body: body ? JSON.stringify(body) : undefined,
  });
  const out = await res.json().catch(() => ({}));
  if (!res.ok) { alert(out.detail || "That didn't save. Check that the server is running and try again."); return null; }
  return out;
}
async function addNote(text) {
  if (!text.trim()) return;
  const note = await api("/notes", "POST", { text });
  if (!note) return;
  state.notes.notes.push(note);
  syncTabs(); renderDetail(false);
}
$("#detail").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-act]");
  if (!b) return;
  const id = b.dataset.id, act = b.dataset.act;
  const all = [...state.notes.notes, ...state.notes.annotations];
  const item = all.find((x) => x.id === id);
  if (act === "edit") { state.editing = id; renderDetail(false); }
  else if (act === "cancel") { state.editing = null; renderDetail(false); }
  else if (act === "save" && item) {
    const text = document.querySelector(`[data-edit-text="${id}"]`).value;
    const saved = await api(`/notes/${id}`, "PUT", { text });
    if (!saved) return;
    Object.assign(item, saved); state.editing = null; renderDetail(false);
  } else if (act === "delete" && item) {
    if (!confirm(item.quote ? "Delete this annotation and its highlight?" : "Delete this note?")) return;
    if (!(await api(`/notes/${id}`, "DELETE"))) return;
    state.notes.notes = state.notes.notes.filter((x) => x.id !== id);
    state.notes.annotations = state.notes.annotations.filter((x) => x.id !== id);
    syncTabs(); renderDetail(false);
    if (item.quote && state.page === item.page) showPage(state.page, state.quote);
  }
});

// page links anywhere in the detail column
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-page]");
  if (!b || !state.data) return;
  showPage(Number(b.dataset.page), b.dataset.quote || null, b.dataset.ann || null);
});

// ---------------- viewer ----------------
const norm = (s) => (s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
function bigrams(s) { const w = norm(s).split(" ").filter(Boolean); const out = new Set(); for (let i = 0; i < w.length - 1; i++) out.add(w[i] + " " + w[i + 1]); return out; }

function markActive(n, quote) {
  document.querySelectorAll(".ptile, .pg").forEach((el) => el.classList.toggle("active", Number(el.dataset.page) === n && (!quote || el.dataset.quote === quote || el.classList.contains("ptile"))));
}

async function showPage(n, quote, focusAnn) {
  if (!state.pdf || n < 1 || n > state.pdf.numPages) return;
  hidePop();
  state.page = n; state.quote = quote;
  markActive(n, quote);
  const meta = state.data.pages.find((p) => p.num === n) || {};
  const who = meta.identity === "mismatch" ? `, belongs to ${meta.patient?.name}` : "";
  $("#vtitle").innerHTML = `<b>Page ${n} of ${state.pdf.numPages}</b> ${esc(meta.title || "")}${meta.date ? `, ${esc(meta.date)}` : ""}${esc(who)}`;
  const body = $("#vbody");
  const quoteBox = quote ? `<p class="vquote">${esc(quote)}</p>` : "";

  if (state.textMode) {
    let txt = esc(meta.layout || "");
    if (quote) {
      const words = norm(quote).split(" ").filter((w) => w.length > 2).slice(0, 6);
      if (words.length) {
        const re = new RegExp(words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("[\\s\\S]{0,40}?"), "i");
        txt = txt.replace(re, (m) => `<mark>${m}</mark>`);
      }
    }
    body.innerHTML = `${quoteBox}<pre class="vtext">${txt}</pre>`;
    body.querySelector("mark")?.scrollIntoView({ block: "center" });
    return;
  }

  const page = await state.pdf.getPage(n);
  const width = Math.max(320, body.clientWidth - 36);
  const base = page.getViewport({ scale: 1 });
  const viewport = page.getViewport({ scale: width / base.width });
  const ratio = window.devicePixelRatio || 1;
  const canvas = document.createElement("canvas");
  canvas.width = viewport.width * ratio; canvas.height = viewport.height * ratio;
  canvas.style.width = viewport.width + "px"; canvas.style.height = viewport.height + "px";
  const wrap = document.createElement("div");
  wrap.className = "vpage"; wrap.style.width = viewport.width + "px"; wrap.style.height = viewport.height + "px";
  wrap.style.setProperty("--scale-factor", viewport.scale);
  wrap.appendChild(canvas);
  body.innerHTML = quoteBox;
  body.appendChild(wrap);
  await page.render({ canvasContext: canvas.getContext("2d"), viewport, transform: ratio !== 1 ? [ratio, 0, 0, ratio, 0, 0] : null }).promise;
  if (state.page !== n) return;
  const content = await page.getTextContent();
  if (state.page !== n) return;

  // saved annotations on this page, drawn under the text layer so text stays selectable
  let focusEl = null;
  state.notes.annotations.filter((a) => a.page === n).forEach((a) => {
    const rects = a.rects.length ? a.rects.map((r) => ({ x: r.x * viewport.width, y: r.y * viewport.height, w: r.w * viewport.width, h: r.h * viewport.height }))
      : quoteBoxes(content, viewport, a.quote);
    rects.forEach((r) => {
      const el = document.createElement("div");
      el.className = "ann" + (a.id === focusAnn ? " focus" : "");
      el.dataset.annId = a.id;
      Object.assign(el.style, { left: r.x + "px", top: r.y + "px", width: r.w + "px", height: r.h + "px" });
      wrap.appendChild(el);
      if (a.id === focusAnn && !focusEl) focusEl = el;
    });
  });

  const tl = document.createElement("div");
  tl.className = "textLayer";
  wrap.appendChild(tl);
  try { await new pdfjsLib.TextLayer({ textContentSource: content, container: tl, viewport }).render(); } catch (err) { console.warn("text layer", err); }
  focusEl?.scrollIntoView({ block: "center" });

  if (quote) {
    let firstEl = null;
    quoteBoxes(content, viewport, quote).forEach((b) => {
      const el = document.createElement("div");
      el.className = "hl";
      Object.assign(el.style, { left: b.x - 2 + "px", top: b.y - 2 + "px", width: b.w + 4 + "px", height: b.h + 4 + "px" });
      wrap.insertBefore(el, tl);
      firstEl = firstEl || el;
    });
    if (!focusEl) firstEl?.scrollIntoView({ block: "center" });
  }
}

// boxes (in viewport pixels) for the text items that match a quote
function quoteBoxes(content, viewport, quote) {
    const q = norm(quote), qb = bigrams(quote);
    const boxes = [];
    for (const it of content.items) {
      const t = norm(it.str);
      if (!t) continue;
      const ib = bigrams(it.str);
      let hit = (t.length >= 4 && q.includes(t));
      if (!hit && ib.size >= 2) { let c = 0; ib.forEach((b) => qb.has(b) && c++); hit = c / ib.size >= 0.5; }
      const [x1, y1, x2, y2] = viewport.convertToViewportRectangle([it.transform[4], it.transform[5], it.transform[4] + it.width, it.transform[5] + it.height]);
      boxes.push({ hit, t, x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1) });
    }
    // short cells (e.g. "88", "H") on the same row as a matched cell
    const rows = boxes.filter((b) => b.hit).map((b) => b.y);
    boxes.forEach((b) => { if (!b.hit && q.includes(b.t) && rows.some((y) => Math.abs(y - b.y) < 3)) b.hit = true; });
    return boxes.filter((b) => b.hit);
}

// ---------------- select text on the fax page to annotate it ----------------
const pop = document.createElement("div");
pop.className = "apop"; pop.hidden = true;
document.body.appendChild(pop);
function hidePop() { pop.hidden = true; state.pending = null; }

function placePop(rect) {
  pop.hidden = false;
  const w = pop.offsetWidth, h = pop.offsetHeight;
  let x = rect.left + rect.width / 2 - w / 2, y = rect.bottom + 8;
  if (y + h > window.innerHeight - 8) y = rect.top - h - 8;
  pop.style.left = Math.max(8, Math.min(x, window.innerWidth - w - 8)) + "px";
  pop.style.top = Math.max(8, y) + "px";
}

$("#vbody").addEventListener("mouseup", () => setTimeout(() => {
  const sel = window.getSelection();
  if (!sel || sel.isCollapsed || !state.page) return;
  const text = sel.toString().replace(/\s+/g, " ").trim();
  const range = sel.getRangeAt(0);
  const host = range.commonAncestorContainer.nodeType === 1 ? range.commonAncestorContainer : range.commonAncestorContainer.parentElement;
  if (!text || !host.closest(".textLayer, .vtext")) return;
  const wrap = host.closest(".vpage");
  let rects = [];
  if (wrap) {
    const W = wrap.getBoundingClientRect();
    rects = [...range.getClientRects()].filter((r) => r.width > 1 && r.height > 1)
      .map((r) => ({ x: (r.left - W.left) / W.width, y: (r.top - W.top) / W.height, w: r.width / W.width, h: r.height / W.height }))
      .filter((r) => r.x > -0.01 && r.y > -0.01 && r.x < 1 && r.y < 1);
  }
  state.pending = { page: state.page, quote: text.slice(0, 2000), rects };
  pop.innerHTML = `<button class="btn btn-ink" type="button" data-pop="start">${icon("annotations")} Annotate</button>`;
  placePop(range.getBoundingClientRect());
}, 0));

pop.addEventListener("mousedown", (e) => { if (e.target.closest("button")) e.preventDefault(); });
pop.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-pop]");
  if (!b || !state.pending) return;
  if (b.dataset.pop === "start") {
    const r = pop.getBoundingClientRect();
    pop.innerHTML = `<form class="apop-form">
      <blockquote class="aquote">${esc(state.pending.quote.length > 180 ? state.pending.quote.slice(0, 180) + "…" : state.pending.quote)}</blockquote>
      <textarea rows="3" placeholder="Add a note on this line (optional)"></textarea>
      <div class="row-actions"><button class="btn btn-ink" type="button" data-pop="save">Save annotation</button><button class="btn" type="button" data-pop="cancel">Cancel</button></div>
    </form>`;
    placePop({ left: r.left, width: r.width, top: r.top, bottom: r.top - 8 });
    pop.querySelector("textarea").focus();
    pop.querySelector("textarea").addEventListener("keydown", (ev) => { if (ev.key === "Enter" && (ev.metaKey || ev.ctrlKey)) pop.querySelector('[data-pop="save"]').click(); });
  } else if (b.dataset.pop === "cancel") {
    hidePop(); window.getSelection()?.removeAllRanges();
  } else if (b.dataset.pop === "save") {
    const ann = await api("/annotations", "POST", { ...state.pending, text: pop.querySelector("textarea").value });
    if (!ann) return;
    state.notes.annotations.push(ann);
    hidePop(); window.getSelection()?.removeAllRanges();
    syncTabs();
    if (state.view === "annotations") renderDetail(false);
    if (ann.page === state.page) showPage(state.page, state.quote, ann.id);
  }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !pop.hidden) hidePop(); });
document.addEventListener("mousedown", (e) => { if (!pop.hidden && !pop.contains(e.target) && !e.target.closest(".textLayer, .vtext")) hidePop(); });

// clicking a saved highlight opens it in the Annotations tab
$("#vbody").addEventListener("click", (e) => {
  const sel = window.getSelection();
  if (sel && !sel.isCollapsed) return;
  const wrap = e.target.closest(".vpage");
  if (!wrap) return;
  const hit = [...wrap.querySelectorAll(".ann")].find((el) => {
    const r = el.getBoundingClientRect();
    return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
  });
  if (!hit) return;
  if (state.view !== "annotations") setView("annotations");
  const row = document.querySelector(`[data-item="${hit.dataset.annId}"]`);
  row?.scrollIntoView({ block: "center", behavior: "smooth" });
  row?.classList.remove("flash"); void row?.offsetWidth; row?.classList.add("flash");
});

$("#vprev").addEventListener("click", () => showPage(state.page - 1));
$("#vnext").addEventListener("click", () => showPage(state.page + 1));
$("#vmode").addEventListener("click", (e) => {
  state.textMode = !state.textMode;
  e.target.setAttribute("aria-pressed", String(state.textMode));
  e.target.textContent = state.textMode ? "Show fax page" : "Show extracted text";
  if (state.page) showPage(state.page, state.quote);
});

// ---------------- upload ----------------
async function upload(file) {
  if (!file) return;
  $("#queue-head").textContent = `Triaging ${file.name}…`;
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch("/api/upload", { method: "POST", body: fd });
  const out = await res.json().catch(() => ({}));
  $("#queue-head").textContent = res.ok ? "Patients, most urgent first" : `Upload failed: ${out.detail || res.status}`;
  if (res.ok) loadQueue(out.id);
}
$("#add-btn").addEventListener("click", () => $("#file").click());
$("#file").addEventListener("change", (e) => upload(e.target.files[0]));
const q = $("#queue");
["dragenter", "dragover"].forEach((ev) => q.addEventListener(ev, (e) => { e.preventDefault(); q.classList.add("dragging"); }));
["dragleave", "drop"].forEach((ev) => q.addEventListener(ev, (e) => { e.preventDefault(); q.classList.remove("dragging"); }));
q.addEventListener("drop", (e) => upload(e.dataTransfer.files[0]));

loadQueue();
