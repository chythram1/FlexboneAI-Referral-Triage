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

const state = { mode: "packet", how: null, howId: null, howData: null, list: [], current: null, open: null, view: "overview", data: null, factById: {}, pdf: null, page: null, quote: null, textMode: false, factFilter: "used",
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
    if (id === state.current && state.mode === "packet") { state.open = state.open === id ? null : id; syncTabs(); return; }
    state.view = "overview";
    select(id);
  }));
  document.querySelectorAll(".subtab").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.pid !== state.current) { state.view = b.dataset.view; select(b.dataset.pid); return; }
    if (state.mode !== "packet") setMode("packet");
    setView(b.dataset.view);
  }));
}
// toggle classes instead of re-rendering, so the open/close animation plays
function syncTabs() {
  document.querySelectorAll(".ptab[data-tab]").forEach((t) => {
    const id = t.dataset.tab, open = id === state.open;
    t.classList.toggle("open", open);
    t.querySelector(".ptab-btn").setAttribute("aria-expanded", String(open));
    const here = state.mode === "packet";
    t.querySelector(".ptab-btn").setAttribute("aria-current", String(here && id === state.current));
    t.querySelectorAll(".subtab").forEach((s) => s.setAttribute("aria-current", String(here && open && s.dataset.view === state.view)));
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
  setMode("packet");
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
  if (!data || state.mode !== "packet") return;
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
      <div class="pbtns"><button class="btn" id="rerun" type="button">Re-run</button>
        <button class="btn btn-danger" id="delete-patient" type="button">Delete patient</button></div>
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
  $("#delete-patient").addEventListener("click", () => deletePatient(data));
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

async function deletePatient(data) {
  const name = data.decision.patient?.name || data.filename;
  if (!confirm(`Delete ${name}? This removes ${data.filename}, its saved results and its notes from this computer. It can't be undone.`)) return;
  const res = await fetch(`/api/packets/${encodeURIComponent(data.id)}`, { method: "DELETE" });
  if (!res.ok) { alert("Could not delete this patient."); return; }
  if (state.howId === data.id) state.howId = null;
  state.current = state.open = null;
  state.data = null;
  $("#vbody").innerHTML = `<p class="vempty">Click any page number to open the fax page here, with the quoted text highlighted.</p>`;
  $("#vtitle").textContent = "No page open";
  await loadQueue();
  if (!state.list.length) $("#detail").innerHTML = `<div class="card"><p class="empty">No patients left. Drop a referral PDF on the left to add one.</p></div>`;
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
  if (!b || !state.data || state.mode !== "packet") return;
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

// ---------------- how it works: one packet followed through the code ----------------
const FAQ = [
  ["Why did I use fixed rules instead of letting an AI model decide?", `
    <p>I wanted every decision to be traceable. Each route points to the exact quote and page it came from, the rule that fired, the rubric step and the guideline behind it, so a coordinator can check the tool's work instead of trusting it. Fixed rules also give the same answer for the same packet every time, and they're easy to test, since each rule has short guideline cases that run in a second.</p>
    <p>A model can be useful for finding facts the keyword lists miss, so that's the only job I gave it. Its facts go through the same rules, and a fact whose quote isn't on the page is never used.</p>`],
  ["When could the fixed rules go wrong?", `
    <ul>
      <li><b>Wording the vocabulary doesn't know.</b> If a note describes a symptom in words none of the patterns in <code class="c">vocab.py</code> cover, the tool doesn't see it. Groq is there to catch some of these, and a packet with no recognized problem is held for a person instead of guessed.</li>
      <li><b>Negation read too broadly.</b> The negation check looks for words like “no” or “not” up to 7 words before a match, so “No improvement in his chest pain” and “She does not know why the chest pain started” are both read as denied, even though the chest pain is real. I checked both sentences against the code. This is the mistake I worry about most, because it can hide a red flag.</li>
      <li><b>Dates that are estimated.</b> “Last Tuesday” or “two days ago” is worked out from the note's date. If the note date is wrong, a TIA can fall outside the 48-hour window.</li>
      <li><b>Fixed cutoffs.</b> The windows are set numbers. The TIA rule uses 48 hours, while the AHA uses 72, and the 12-month cutoff for old imaging is my own judgment.</li>
      <li><b>Pages it can't read.</b> A scanned or handwritten page has no text, so it's flagged as unreadable and a person has to read it.</li>
      <li><b>Name mismatches.</b> A page is excluded when its name or date of birth doesn't match the cover. A typo or a nickname on a real page could exclude it, but the tool flags it as another patient's page so a person sees it.</li>
      <li><b>Keywords for other specialties.</b> Words like “abdominal pain” or “anxiety” in the reason for referral point to another specialty. They only send a packet back when no clinic route was found, but they can still be wrong.</li>
    </ul>`],
  ["What does the tool do when it isn't sure?", `
    <p>It holds or flags instead of guessing. A packet with no destination is held for a person, a missing or unreadable page holds the next step, and anything that needs a clinician's eyes, like an emergency route or another patient's page, is marked for clinician review. Every flag has a severity, a plain message and the pages it's about.</p>`],
  ["Can the Groq model change the decision?", `
    <p>Only by adding facts. The model returns facts with an exact quote, and each quote is checked against the page it cites. A fact that fails the check is shown crossed out and isn't used, and a fact the keyword pass already found isn't added twice. The decision still comes from the same rules. On all 11 packets I tested, the result with the model matched the keyword-only result.</p>`],
  ["How did I check that it works?", `
    <ul>
      <li><b>Negation:</b> on the NegEx corpus of 2,376 sentences from real clinical reports, the negation check scores an F1 of 0.955, compared to 0.931 for the NegEx reference.</li>
      <li><b>Routing:</b> on the held-out half of MTSamples, 49 of 74 cardiology, orthopedic and neurology notes went to the right clinic, and 80 of 101 notes from other specialties were kept out of all three clinics.</li>
      <li><b>Guideline cases:</b> 56 short cases taken from the guidelines test the edges of each rule, like a TIA from yesterday compared to nine days ago.</li>
      <li><b>Packets:</b> the sample packets are checked against the answers I worked out by hand.</li>
    </ul>
    <p>None of this proves the urgency calls are right on real referrals, which is why a clinician review of a sample is my next step.</p>`],
  ["How would I add a new symptom?", `
    <p>I'd add an entry to <code class="c">CONCEPTS</code> in <code class="c">vocab.py</code> with a label, a category, a specialty and the regex patterns that find it. A concept with a specialty that shows up in the reason for referral already routes to that clinic through the <code class="c">ROUTE-</code> rules. If it's an emergency, it also needs its own rule in <code class="c">decide.py</code>, and I'd add a guideline case to the tests so the rule can't break silently later.</p>`],
  ["Is patient information sent anywhere?", `
    <p>Without a Groq key, everything runs on this computer. With a key, the packet's text is sent to Groq to extract facts. Notes and annotations are saved in the <code class="c">notes/</code> folder, which is kept out of git.</p>`],
];

function setMode(m) {
  state.mode = m;
  $(".work").classList.toggle("how", m === "how");
  $("#how-btn").setAttribute("aria-current", String(m === "how"));
  syncTabs();
}

async function openHow() {
  setMode("how");
  $("#crumb").textContent = "How the tool works";
  if (!state.how) state.how = await fetch("/api/how").then((r) => (r.ok ? r.json() : null)).catch(() => null);
  await loadHow(state.howId || state.current || state.list[0]?.id);
}

async function loadHow(id) {
  state.howId = id;
  if (!id) { $("#detail").innerHTML = `<div class="card"><p class="empty">Add a packet to see how it moves through the tool.</p></div>`; return; }
  $("#detail").innerHTML = `<div class="card"><p class="empty">Loading…</p></div>`;
  const data = state.data && state.data.id === id ? state.data
    : await fetch(`/api/packets/${encodeURIComponent(id)}`).then((r) => (r.ok ? r.json() : null));
  if (state.mode !== "how" || state.howId !== id) return;
  state.howData = data;
  renderHow();
}

// Python's patterns run as-is in JavaScript, so the page can show exactly which words matched.
const reOf = (src, flags = "i") => { try { return new RegExp(src, flags); } catch { return null; } };
function findMatch(sent, concept) {
  const c = state.how?.concepts[concept];
  for (const p of c?.patterns || []) {
    const m = reOf(p)?.exec(sent);
    if (m) return { s: m.index, e: m.index + m[0].length };
  }
  return null;
}
function lastHit(src, text) {
  const g = reOf(src, "gi");
  let m, last = null;
  while (g && (m = g.exec(text))) { last = { s: m.index, e: m.index + m[0].length }; if (!m[0]) g.lastIndex++; }
  return last;
}
function marked(sent, spans) {
  let out = "", i = 0;
  spans.filter((sp) => sp && Number.isInteger(sp.s)).sort((a, b) => a.s - b.s).forEach((sp) => {
    if (sp.s < i) return;
    out += esc(sent.slice(i, sp.s)) + `<mark class="${sp.cls}">${esc(sent.slice(sp.s, sp.e))}</mark>`;
    i = sp.e;
  });
  return out + esc(sent.slice(i));
}
// a concept's "require" pattern, shown underlined next to the main match
function reqSpan(sent, concept) {
  const r = state.how?.concepts[concept]?.require?.[0];
  const m = r && reOf(r)?.exec(sent);
  return m ? { s: m.index, e: m.index + m[0].length, cls: "req" } : null;
}
const hitSpan = (src, text, cls) => { const h = lastHit(src, text); return h ? { ...h, cls } : null; };
const trunc = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

function pickExample(facts, extra = () => true) {
  const ok = facts.filter((f) => findMatch(f.quote, f.concept) && extra(f));
  const short = ok.filter((f) => f.quote.length <= 220);
  const f = bestFact(short.length ? short : ok);
  return f ? { f, m: findMatch(f.quote, f.concept) } : null;
}

function vocabEntry(name) {
  const c = state.how.concepts[name];
  const pats = (c.patterns || []).map((p) => `        r"${trunc(p, 120)}",`).join("\n");
  return [`CONCEPTS = {`, `    ...`, `    "${name}": {`, `        "label": "${c.label}",`, `        "category": "${c.category}",`,
    c.specialty ? `        "specialty": "${c.specialty}",` : null, `        "patterns": [`, pats, `        ],`,
    c.require ? `        "require": [r"${trunc(c.require[0], 80)}"],` : null, `    },`, `    ...`, `}`].filter((l) => l !== null).join("\n");
}

function factJson(f) {
  const keep = ["id", "concept", "page", "section", "quote", "negated", "context", "event_date", "source", "verified"];
  return "{\n" + keep.map((k) => `    "${k}": ${JSON.stringify(k === "quote" ? trunc(f[k], 70) : f[k])},`).join("\n") + "\n}";
}

const code = (s) => `<code class="c">${esc(s)}</code>`;
const live = (title, inner) => `<div class="hlive"><div class="hlive-head">${esc(title)}</div>${inner}</div>`;
const kv = (pairs) => `<div class="kv">${pairs.map(([n, t]) => `<span><b>${n}</b> ${esc(t)}</span>`).join("")}</div>`;
const trace = (sentence, note) => `<div class="tline">${sentence}<small>${note}</small></div>`;

function renderHow() {
  const data = state.howData, how = state.how;
  if (!data || !how) { $("#detail").innerHTML = `<div class="card"><p class="empty">Could not load the walkthrough.</p></div>`; return; }
  const d = data.decision;
  const pt = d.patient || {};
  const used = usedFactIds(d);
  const kw = data.facts.filter((f) => f.source === "rules" && !f.excluded);
  const llm = data.facts.filter((f) => f.source === "llm");
  const negSrc = `\\b(?:${how.neg_words.join("|")})\\b`;

  const usedEx = pickExample(kw.filter((f) => used.has(f.id) && !f.negated));
  const negEx = pickExample(kw.filter((f) => f.negated), (f) => lastHit(negSrc, f.quote.slice(0, findMatch(f.quote, f.concept).s)))
    || pickExample(kw.filter((f) => f.negated));
  const histEx = pickExample(kw.filter((f) => f.context === "history" && !f.negated), (f) => lastHit(how.historical, f.quote.slice(0, findMatch(f.quote, f.concept).s)))
    || pickExample(kw.filter((f) => f.context === "history" && !f.negated));

  const where = (f) => `Page ${f.page}${f.section ? `, ${esc(f.section)}` : ""}`;
  const label = (f) => esc(state.how.concepts[f.concept]?.label || f.label);
  const tiles = (extra) => `<div class="pmap tight">${data.pages.map((p) => `
    <div class="ptile static ${extra && p.excluded ? "excluded" : ""}"><b>${p.num}</b><span>${esc(p.type_label)}</span>
      <span>${esc(extra ? ({ match: "Matches patient", mismatch: "Other patient", unknown: "No patient header" }[p.identity] || "") : p.date || "Undated")}</span></div>`).join("")}</div>`;

  const ctxCount = (c) => kw.filter((f) => f.context === c && !f.negated).length;
  const concepts = Object.keys(how.concepts).length;

  // which line of the next-step ladder applied
  const act = d.next_step.action;
  const hit = act === "call_now" ? 1 : act === "review" ? 3 : act === "return" ? 4 : act === "schedule" ? 5 : d.routes.length ? 2 : 0;
  const ladder = [["No destination found", "Hold"], ["Any route to the ED", "Call now"], ["A page is missing or unreadable", "Hold"],
    ["Something needs clinician review", "Review"], ["Only back to the referrer", "Return"], ["Otherwise", "Schedule"]];

  const steps = [
    {
      title: "Upload and fingerprint the PDF", code: ["app.py  /api/upload", "pipeline.py  process()"],
      text: `The PDF is saved to ${code("packets/")} and passed to ${code("process()")}, which takes a SHA-256 fingerprint of the file's bytes and looks for a saved result named after it. If one exists, the result shows instantly. If not, steps 2 to 8 run and the result is saved for next time. The file name also holds the mode and a logic version, so turning Groq on or changing a rule never shows a stale result.`,
      live: live("This packet", `<p>Saved result: ${code(`cache/${data.sha}-${data.mode}-v${how.version}.json`)}</p>
        ${kv([[data.mode === "rules" ? "Keyword matching" : "Keyword matching + Groq", "mode"]])}`),
    },
    {
      title: "Read every page into structured text", code: ["pdf_reader.py  read_packet()", "parse_page()", "_parse_cover()"],
      text: `pypdf pulls each page's text in layout mode, which keeps columns lined up the way the fax looks. ${code("parse_page()")} then fixes ligature characters (so a printed “Soﬁa” reads as Sofia), strips the fax footer, reads the ${code("PATIENT:")} and ${code("DOB:")} header with a regex, sorts the page into a type from its title, splits it into sections at every ALL-CAPS heading, and finds the page date. ${code("_parse_cover()")} reads the cover sheet for the sender, the patient, the stated page count and the priority box.`,
      live: live("This packet", `<p>${data.page_count} pages read. Sent by ${esc(d.referrer || "an unknown sender")}, faxed ${esc(d.fax_datetime || "at an unknown time")}.</p>${tiles(false)}`),
    },
    {
      title: "Match every sentence against vocab.py", code: ["extract_rules.py  extract()", "vocab.py  CONCEPTS"],
      text: `Each section is split into sentences (lab, list and form pages go line by line). Every sentence is tested against every concept in ${code("CONCEPTS")}, a dictionary where the key is a concept name and the value holds its label, category, specialty and the regex ${code("patterns")} that find it. Some concepts also ${code("require")} a second pattern in the same sentence, so ${code("chest_pain_exertional")} needs an exertion word and a chest word together. Instructions like “call 911 if the pain returns” are skipped for symptoms. A few things have their own regex instead: heart rate and blood pressure numbers, lab rows marked H or L, and problems none of the clinics treat (${code("OUT_OF_SCOPE")}, only in reason-for-referral style sections).`,
      figure: usedEx ? `<div class="fig2">
          <div><p class="figcap">The vocab.py entry that matched</p><pre class="codeblk">${esc(vocabEntry(usedEx.f.concept))}</pre></div>
          <div><p class="figcap">The sentence it matched, from this packet</p>${trace(marked(usedEx.f.quote, [{ ...usedEx.m, cls: "m" }, reqSpan(usedEx.f.quote, usedEx.f.concept)]),
            `${where(usedEx.f)}. Highlighted: the words the pattern found.${reqSpan(usedEx.f.quote, usedEx.f.concept) ? " Underlined: the second pattern it requires." : ""}`)}</div>
        </div>` : "",
      live: live("This packet", kv([[concepts, "concepts in vocab.py"], [kw.length, "keyword facts found"], [new Set(kw.map((f) => f.concept)).size, "different concepts"],
        [kw.filter((f) => f.concept === "other_specialty").length, "out-of-scope problems"]])),
    },
    {
      title: "Read the words around each match", code: ["is_negated()", "is_historical()", "_context()"],
      text: `A match isn't a finding yet. ${code("is_negated()")} looks back up to 7 words in the same clause for ${how.neg_words.map((w) => `“${esc(w)}”`).slice(0, 6).join(", ")} and similar words. A negation that opens a comma list covers the whole list, “Chest pain: No” counts too, and “but” or a new heading ends its reach. ${code("_context()")} then labels the fact: <b>history</b> if it's in a history section or follows “history of”, “s/p” or “prior”, <b>family</b> if it's about a relative, <b>plan</b> if it's in the plan, and <b>clinical</b> otherwise. Each match becomes a fact like the one below.`,
      figure: `<div class="trace">
          ${negEx ? trace(marked(negEx.f.quote, [{ ...negEx.m, cls: "m" }, hitSpan(negSrc, negEx.f.quote.slice(0, negEx.m.s), "neg")]),
            `${where(negEx.f)}. <b>${label(negEx.f)}</b> is denied, so it's recorded as explicitly absent and can never trigger a rule.`) : ""}
          ${histEx ? (() => { const t = hitSpan(how.historical, histEx.f.quote.slice(0, histEx.m.s), "hist");
            return trace(marked(histEx.f.quote, [{ ...histEx.m, cls: "m" }, t]),
              `${where(histEx.f)}. <b>${label(histEx.f)}</b> is past history ${t ? "because of the marked words" : `because it's in the ${esc(histEx.f.section || "history")} section`}, so it's kept as background, not a current problem.`); })() : ""}
          ${usedEx ? `<div><p class="figcap">The fact saved for the match in step 3</p><pre class="codeblk">${esc(factJson(usedEx.f))}</pre></div>` : ""}
        </div>`,
      live: live("This packet", kv([[ctxCount("clinical"), "current (clinical)"], [kw.filter((f) => f.negated).length, "explicitly absent"],
        [ctxCount("history"), "past history"], [ctxCount("family"), "family history"], [ctxCount("plan"), "in the plan"]])),
    },
    {
      title: "Ask the model for anything missed (optional)", code: ["extract_llm.py  extract()", "verify_quote()"],
      text: `With a Groq key in ${code(".env")}, the packet text and the same concept list are sent to the model, which returns facts with an exact quote and page. ${code("verify_quote()")} checks that the quote is really on that page. If it isn't, the fact is shown crossed out and never used. ${code("process()")} only adds a model fact when the keyword pass didn't already find that concept on that page, so the rules in step 7 can't tell which extractor found a fact.`,
      live: live("This packet", data.mode === "rules"
        ? `<p>Off for this run, so only keyword facts were used. Add a Groq key to ${code(".env")} to turn it on.</p>`
        : `${kv([[llm.length, "model facts added"], [llm.filter((f) => f.verified).length, "quotes found on the page"], [llm.filter((f) => !f.verified).length, "quotes not found"]])}<p class="small">${esc(data.extractor_status)}</p>`),
    },
    {
      title: "Check the packet before any rule runs", code: ["decide.py  check_identity()", "check_packet()"],
      text: `Every page's name and date of birth is compared with the patient on the cover. A page about someone else is excluded, along with every fact found on it. Then the packet itself is checked: fewer pages than the cover says, a page dated after the fax was sent, imaging more than a year old, no referral letter, and medication or allergy conflicts. Each problem becomes a flag (step 8).`,
      live: live("This packet", `<p>Patient: <b>${esc(pt.name || "unknown")}</b>${pt.dob ? `, DOB ${esc(pt.dob)}` : ""}. The cover says ${data.fax.stated_pages ?? "nothing about how many"} pages, and ${data.page_count} arrived.</p>${tiles(true)}`),
    },
    {
      title: "Apply the rubric rules", code: ["decide.py  apply_rules()", "active()", "route()"],
      text: `Rules never read text. They ask ${code("active()")} for facts by concept name, and it only returns facts that are clinical, not negated, not on an excluded page, quote-checked, and recent enough (chest pain within 14 days, a TIA within 2). Emergency red flags run first and send the patient to the ED plus a follow-up clinic. The clinic rules then add Blue, Red or Green at urgent or routine, and a packet can get more than one. ${code("route()")} keeps the highest urgency for each destination and records the rule, rubric item and guideline. A problem none of the clinics treat goes back to the referrer.`,
      live: live("This packet", d.rules_fired.length ? `<div class="mini">${d.rules_fired.map((r) => `
        <div class="mrow">${code(r.rule)} ${chip(r.dest)} ${r.urgency ? `<span class="pill ${r.urgency}">${esc(cap(r.urgency))}</span>` : `<span class="pill out">Ruled out</span>`}
          <span>${esc(r.text)}</span></div>`).join("")}</div>` : `<p>No rule fired, so a person needs to read this packet.</p>`),
    },
    {
      title: "Pick the next step and sort the flags", code: ["decide.py  run()"],
      text: `The overall urgency is the most urgent route, and if it's above what the referrer marked, it shows as an override. The next step is the first line below that applies. Flags are sorted Must resolve, then Check, then Note. The result is saved to the cache, and the queue re-sorts with the most urgent first, then by fax time.`,
      figure: `<ol class="ladder">${ladder.map(([w, a], i) => `<li class="${i === hit ? "hit" : ""}"><span>${esc(w)}</span><span class="pill ${i === hit ? "emergent" : ""}">${esc(a)}</span></li>`).join("")}</ol>`,
      live: live("This packet", `<p><b>${esc(d.next_step.title)}.</b> ${d.urgency ? `Urgency ${esc(d.urgency)}` : "No urgency"}${d.override ? ", raised above the referrer's" : ""}.
          ${d.routes.map((r) => chip(r.dest)).join(" ")}</p>
        ${d.flags.length ? `<div class="mini">${d.flags.slice(0, 6).map((f) => `<div class="mrow"><span class="pill ${f.severity}">${esc(SEV_NAME[f.severity])}</span>
          <b>${esc(FLAG_NAME[f.type] || f.type)}</b><span>${esc(f.message)}</span></div>`).join("")}
          ${d.flags.length > 6 ? `<p class="small">And ${d.flags.length - 6} more in the Flags tab.</p>` : ""}</div>` : `<p>No flags.</p>`}`),
    },
  ];

  const map = [
    ["pipeline.py", [1], "the PDF and its fingerprint"],
    ["pdf_reader.py", [2], "pages with a type, date, patient and sections"],
    ["extract_rules.py + vocab.py", [3, 4], "facts with a concept, quote, page, negated and context"],
    ["extract_llm.py", [5], "more facts, each quote-checked"],
    ["decide.py", [6, 7, 8], "routes, urgency, next step and flags"],
  ];

  $("#detail").innerHTML = `
    <span class="eyebrow">How it works</span>
    <div class="phead"><div><h1 class="ptitle">How a fax becomes a decision</h1>
      <div class="psub"><span>Eight steps across five files. Pick a packet to see its real numbers at every step.</span></div></div></div>
    <label class="how-pick">Follow this packet
      <select id="how-select">${state.list.filter((p) => !p.error).map((p) => `<option value="${esc(p.id)}" ${p.id === data.id ? "selected" : ""}>${esc((p.patient && p.patient.name) || p.filename)}</option>`).join("")}</select>
    </label>
    <article class="card">${head("The path through the code", "5 files")}
      <div class="cmap">${map.map(([file, nums, out]) => `
        <div class="cmod"><span class="cfile">${esc(file)}</span>
          ${nums.map((n) => `<button type="button" class="cstep" data-goto="${n}"><span>${n}</span>${esc(steps[n - 1].title)}</button>`).join("")}
          <span class="cout">Hands on: ${esc(out)}</span></div>`).join("")}
      </div></article>
    <div class="rail">${steps.map((st, i) => `
      <section class="hstep" id="how-step-${i + 1}"><span class="hnum">${i + 1}</span>
        <article class="card hbody">
          <h2 class="htitle">${esc(st.title)}</h2>
          <div class="hcode">${st.code.map(code).join("")}</div>
          <p class="htext">${st.text}</p>
          ${st.figure || ""}
          ${st.live}
        </article></section>`).join("")}
    </div>
    <article class="card faq">${head("Frequently asked questions", `${FAQ.length} questions`)}
      ${FAQ.map(([q, ans]) => `<details><summary>${esc(q)}</summary><div class="ans">${ans}</div></details>`).join("")}
    </article>`;
  const el = $("#detail");
  el.classList.remove("enter"); void el.offsetWidth; el.classList.add("enter");
  el.scrollTop = 0;
  $("#how-select").addEventListener("change", (e) => loadHow(e.target.value));
  // scroll only the detail column, so the page itself never shifts
  el.querySelectorAll("[data-goto]").forEach((b) => b.addEventListener("click", () => {
    const t = $(`#how-step-${b.dataset.goto}`);
    el.scrollTo({ top: t.getBoundingClientRect().top - el.getBoundingClientRect().top + el.scrollTop - 8,
      behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
}

$("#how-btn").addEventListener("click", openHow);
loadQueue();
