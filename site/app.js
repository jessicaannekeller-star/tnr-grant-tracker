/* TNR Grant Tracker front end. No framework, no build step. */
"use strict";

// If the site isn't on <owner>.github.io/<repo>, set this to "owner/repo".
const REPO_OVERRIDE = "";

const TABS = [
  { id: "open", label: "Open now", match: (g) => g.status === "open" || g.status === "closing_soon" },
  { id: "upcoming", label: "Opening soon", match: (g) => g.status === "upcoming" },
  { id: "rolling", label: "Year-round", match: (g) => g.status === "rolling" },
  { id: "tba", label: "Dates not announced", match: (g) => g.status === "tba" },
  { id: "closed", label: "Past", match: (g) => g.status === "closed" },
  { id: "all", label: "All", match: () => true },
];

const FIT_LABELS = {
  direct: "Built for community cats",
  eligible: "TNR is eligible",
  partial: "TNR as part of a bigger program",
  review: "Newly found, not yet reviewed",
};
const FOCUS_LABELS = {
  tnr: "TNR and community cats", "spay-neuter": "Spay/neuter", medical: "Medical care and equipment",
  adoption: "Adoption programs", dogs: "Dogs", "shelter-operations": "Shelter operations",
  capital: "Buildings and big purchases",
};
const ELIGIBLE_LABELS = {
  nonprofit: "501(c)(3) nonprofits", municipal: "Cities, counties, shelters",
  rescue: "Rescues", clinic: "Spay/neuter clinics", tribal: "Tribal authorities",
  "for-profit-vet": "For-profit vet clinics", "fiscal-sponsor": "Fiscally sponsored groups",
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const state = { data: null, tab: "open", q: "", region: "", fit: "", amount: 0, openId: null };
const $ = (sel, root = document) => root.querySelector(sel);

/* ------------------------------------------------------------ helpers */
function parseDate(iso) {
  if (!iso) return null;
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}
function fmtDate(iso, withYear = true) {
  const d = parseDate(iso);
  if (!d) return "";
  return `${MONTHS[d.getMonth()]} ${d.getDate()}${withYear ? ", " + d.getFullYear() : ""}`;
}
const money = (n) => "$" + Number(n).toLocaleString("en-US");
function amountText(g) {
  if (g.amount_min && g.amount_max) return `${money(g.amount_min)} to ${money(g.amount_max)}`;
  if (g.amount_max) return `Up to ${money(g.amount_max)}`;
  if (g.amount_min) return `From ${money(g.amount_min)}`;
  return "";
}
const FIT_LABEL_SHORT = (f) => FOCUS_LABELS[f] || f;
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function countdown(g) {
  switch (g.status) {
    case "closing_soon":
    case "open":
      if (g.days_to_close == null) return "Open, no deadline posted";
      if (g.days_to_close === 0) return "Closes today";
      return `${plural(g.days_to_close, "day")} left`;
    case "upcoming":
      return g.days_to_open === 1 ? "Opens tomorrow" : `Opens in ${g.days_to_open} days`;
    case "rolling": return "Apply anytime";
    case "tba": return "Watching for dates";
    case "closed": {
      if (g.close_date) {
        const ago = -g.days_to_close;
        return ago < 60 ? `Closed ${plural(ago, "day")} ago` : `Closed ${fmtDate(g.close_date)}`;
      }
      return "Closed";
    }
  }
  return "";
}

/* the big date on the left of each row */
function whenParts(g) {
  const useOpen = g.status === "upcoming";
  const iso = useOpen ? g.open_date : g.close_date;
  if (g.status === "rolling") return ["Any", "time", "year-round"];
  if (!iso && g.status === "closed" && g.open_date) {
    const o = parseDate(g.open_date);
    return [String(o.getDate()), `${MONTHS[o.getMonth()]} ${o.getFullYear()}`, "opened"];
  }
  if (!iso) return ["TBA", "", g.status === "closed" ? "closed" : "dates"];
  const d = parseDate(iso);
  const cap = useOpen ? "opens" : g.status === "closed" ? "closed" : "deadline";
  return [String(d.getDate()), `${MONTHS[d.getMonth()]} ${d.getFullYear()}`, cap];
}

function repoSlug() {
  if (REPO_OVERRIDE) return REPO_OVERRIDE;
  const host = location.hostname;
  if (host.endsWith(".github.io")) {
    const owner = host.split(".")[0];
    const repo = location.pathname.split("/").filter(Boolean)[0] || `${owner}.github.io`;
    return `${owner}/${repo}`;
  }
  return "";
}

function toast(msg) {
  const t = document.createElement("div");
  t.className = "toast";
  t.setAttribute("role", "status");
  t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 2200);
}

/* ------------------------------------------------------------ calendar */
function icsFor(g) {
  const esc = (s) => s.replace(/\\/g, "\\\\").replace(/[;,]/g, (m) => "\\" + m).replace(/\n/g, "\\n");
  const ymd = (iso) => iso.replace(/-/g, "");
  const next = (iso) => { const d = parseDate(iso); d.setDate(d.getDate() + 1);
    return `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}`; };
  const stamp = new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const ev = [];
  if (g.open_date && g.status === "upcoming") ev.push(["open", g.open_date, "Opens: "]);
  if (g.close_date) ev.push(["close", g.close_date, "Deadline: "]);
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//TNR Grant Tracker//EN"];
  for (const [kind, iso, prefix] of ev) {
    lines.push("BEGIN:VEVENT", `UID:${g.id}-${kind}@tnr-grant-tracker`, `DTSTAMP:${stamp}`,
      `DTSTART;VALUE=DATE:${ymd(iso)}`, `DTEND;VALUE=DATE:${next(iso)}`,
      `SUMMARY:${esc(prefix + g.title + (g.dates_estimated ? " (estimated)" : ""))}`,
      `DESCRIPTION:${esc(g.funder + "\n" + g.url)}`, `URL:${g.url}`, "END:VEVENT");
  }
  lines.push("END:VCALENDAR");
  return lines.join("\r\n");
}
function downloadIcs(g) {
  const blob = new Blob([icsFor(g)], { type: "text/calendar" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${g.id}.ics`;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  toast("Calendar file downloaded");
}

/* ------------------------------------------------------------ hero */
function renderHero(data) {
  const live = data.grants.filter((g) => g.status === "open" || g.status === "closing_soon");
  const withDeadline = live.filter((g) => g.close_date);
  const upcoming = data.grants.filter((g) => g.status === "upcoming");
  let g, kicker, iso;
  if (withDeadline.length) { g = withDeadline[0]; kicker = "Next deadline"; iso = g.close_date; }
  else if (upcoming.length) { g = upcoming[0]; kicker = g.dates_estimated ? "Next window opens (estimated)" : "Next window opens"; iso = g.open_date; }

  const holder = $("#next-tag");
  if (g) {
    const a = document.createElement("a");
    a.className = "tag";
    a.href = `#grant=${g.id}`;
    a.innerHTML = `<span class="tag-kicker"></span><span class="tag-date"></span>
      <span class="tag-title"></span><span class="tag-funder"></span><span class="tag-count"></span>`;
    $(".tag-kicker", a).textContent = kicker;
    $(".tag-date", a).textContent = fmtDate(iso, false);
    $(".tag-title", a).textContent = g.title;
    $(".tag-funder", a).textContent = `${g.funder}, ${g.region}`;
    $(".tag-count", a).textContent = countdown(g);
    holder.replaceChildren(a);
  } else {
    holder.hidden = true;
  }

  const c = data.counts;
  const open = c.open + c.closing_soon;
  $("#tally").innerHTML =
    `<b>${open}</b> open now, <b>${c.upcoming}</b> opening soon, <b>${c.rolling}</b> year-round, ` +
    `and <b>${c.closed}</b> past cycles kept for reference.`;
}

/* ------------------------------------------------------------ alerts + footer */
function renderAlerts(data) {
  if (!data.alerts || !data.alerts.length) return;
  const ul = $("#alert-list");
  for (const a of data.alerts) {
    const li = document.createElement("li");
    const link = document.createElement("a");
    link.href = a.url; link.target = "_blank"; link.rel = "noopener";
    link.textContent = a.name;
    li.append(link, ` changed ${fmtDate(a.changed)}`);
    for (const h of a.highlights || []) {
      const s = document.createElement("span");
      s.className = "hl"; s.textContent = `"${h}"`;
      li.appendChild(s);
    }
    ul.appendChild(li);
  }
  $("#alerts").hidden = false;
}

function renderFooter(data) {
  const ul = $("#sources");
  for (const s of data.sources || []) {
    const li = document.createElement("li");
    const a = document.createElement("a");
    a.href = s.url; a.target = "_blank"; a.rel = "noopener"; a.textContent = s.name;
    li.appendChild(a);
    if (s.error) {
      const e = document.createElement("span");
      e.className = "err"; e.textContent = " (couldn't reach on last check)";
      li.appendChild(e);
    }
    ul.appendChild(li);
  }
  if (!ul.children.length) ul.innerHTML = "<li>Funder pages are added after the first daily run.</li>";
  const gen = new Date(data.generated_at);
  $("#stamp").textContent = `Data updated ${gen.toLocaleString("en-US", { dateStyle: "long", timeStyle: "short" })}.`;

  const slug = repoSlug();
  const suggest = $("#suggest-link");
  if (slug) suggest.href = `https://github.com/${slug}/issues/new?template=suggest-grant.yml`;
  else suggest.hidden = true;
}

/* ------------------------------------------------------------ timeline */
function renderTimeline(data) {
  const today = parseDate(data.today);
  const start = new Date(today.getFullYear(), today.getMonth() - 3, 1);
  const end = new Date(today.getFullYear(), today.getMonth() + 10, 1);
  const span = end - start;
  const pct = (d) => Math.max(0, Math.min(100, ((d - start) / span) * 100));

  const rows = data.grants
    .filter((g) => g.status !== "rolling" && (g.open_date || g.close_date))
    .map((g) => {
      const o = parseDate(g.open_date) || parseDate(g.close_date);
      let c = parseDate(g.close_date);
      const openEnded = !c;
      if (!c) {
        // Closed with no published close date: draw a short faded stub, not a bar to the edge.
        c = g.status === "closed" ? new Date(o.getFullYear(), o.getMonth(), o.getDate() + 30) : end;
      }
      return { g, o, c, openEnded };
    })
    .filter((r) => r.c >= start && r.o < end)
    .sort((a, b) => a.o - b.o);

  const grid = document.createElement("div");
  grid.className = "tl-grid";

  const months = document.createElement("div");
  months.className = "tl-months";
  const nMonths = (end.getFullYear() - start.getFullYear()) * 12 + end.getMonth() - start.getMonth();
  months.style.gridTemplateColumns = `repeat(${nMonths}, 1fr)`;
  for (let i = 0; i < nMonths; i++) {
    const m = new Date(start.getFullYear(), start.getMonth() + i, 1);
    const s = document.createElement("span");
    s.textContent = MONTHS[m.getMonth()] + (m.getMonth() === 0 || i === 0 ? ` ${m.getFullYear()}` : "");
    months.appendChild(s);
  }
  grid.appendChild(months);

  const body = document.createElement("div");
  body.style.position = "relative";
  for (const r of rows) {
    const row = document.createElement("div");
    row.className = "tl-row";
    const label = document.createElement("div");
    label.className = "tl-label";
    const btn = document.createElement("button");
    btn.textContent = r.g.title;
    btn.title = `${r.g.title} (${r.g.funder})`;
    btn.addEventListener("click", () => openGrant(r.g.id));
    label.appendChild(btn);
    const track = document.createElement("div");
    track.className = "tl-track";
    const bar = document.createElement("div");
    bar.className = `tl-bar s-${r.g.status}` + (r.g.dates_estimated ? " est" : "") + (r.openEnded ? " open-ended" : "");
    const left = pct(r.o);
    bar.style.left = left + "%";
    bar.style.width = Math.max(pct(r.c) - left, 0.8) + "%";
    bar.title = `${r.g.title}: ${fmtDate(r.g.open_date) || "?"} to ${fmtDate(r.g.close_date) || "no close date"}`;
    track.appendChild(bar);
    row.append(label, track);
    body.appendChild(row);
  }
  const line = document.createElement("div");
  line.className = "tl-today";
  line.style.left = `calc(var(--tl-label) + (100% - var(--tl-label)) * ${pct(today) / 100})`;
  line.innerHTML = "<span>Today</span>";
  body.appendChild(line);
  grid.appendChild(body);

  const legend = document.createElement("div");
  legend.className = "tl-legend";
  legend.innerHTML = `
    <span><i style="background:var(--open)"></i>Open</span>
    <span><i style="background:var(--tag);box-shadow:inset 0 0 0 2px var(--soon)"></i>Closing within 14 days</span>
    <span><i style="background:var(--upcoming)"></i>Announced, not open yet</span>
    <span><i style="background:repeating-linear-gradient(135deg,var(--upcoming) 0 4px,#A9BCCD 4px 8px)"></i>Estimated</span>
    <span><i style="background:var(--closed);opacity:.55"></i>Closed</span>`;

  const host = $("#timeline");
  if (!rows.length) {
    host.textContent = "No dated windows in this period.";
    return;
  }
  host.replaceChildren(grid, legend);
}

/* ------------------------------------------------------------ list */
function filtered(data) {
  const q = state.q.trim().toLowerCase();
  const tab = TABS.find((t) => t.id === state.tab);
  return data.grants.filter((g) => {
    if (!tab.match(g)) return false;
    if (state.region === "__national" && g.region !== "National") return false;
    if (state.region && state.region !== "__national" && g.region !== state.region) return false;
    if (state.fit === "review" && g.tnr_fit !== "review") return false;
    if (state.fit && state.fit !== "review" && !(g.focus || []).includes(state.fit)) return false;
    if (state.amount && !((g.amount_max || g.amount_min || 0) >= state.amount)) return false;
    if (q) {
      const hay = [g.title, g.funder, g.region, g.notes, g.amount_note, ...(g.criteria || []),
        ...(g.focus || []).map(FIT_LABEL_SHORT)].join(" ").toLowerCase();
      if (!q.split(/\s+/).every((w) => hay.includes(w))) return false;
    }
    return true;
  });
}

function renderTabs(data) {
  const wrap = $("#tabs");
  wrap.replaceChildren();
  for (const t of TABS) {
    const n = data.grants.filter(t.match).length;
    const b = document.createElement("button");
    b.className = "tab";
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", String(state.tab === t.id));
    b.setAttribute("aria-controls", "list");
    b.innerHTML = `${t.label}<span class="n">${n}</span>`;
    b.addEventListener("click", () => { state.tab = t.id; syncHash(); renderTabs(data); renderList(data); });
    wrap.appendChild(b);
  }
}

function fact(dl, label, value) {
  if (!value) return;
  const div = document.createElement("div");
  const dt = document.createElement("dt"); dt.textContent = label;
  const dd = document.createElement("dd"); dd.textContent = value;
  div.append(dt, dd);
  dl.appendChild(div);
}

function renderRow(g) {
  const li = $("#row-tpl").content.firstElementChild.cloneNode(true);
  li.id = `g-${g.id}`;
  if (g.status === "closed") li.classList.add("is-closed");
  const [day, mon, cap] = whenParts(g);
  $(".when-day", li).textContent = day;
  $(".when-mon", li).textContent = mon;
  $(".when-cap", li).textContent = cap;

  const title = $(".g-title", li);
  title.textContent = g.title;
  if (g.dates_estimated) title.insertAdjacentHTML("beforeend", '<span class="flag">Estimated dates</span>');
  if (g.source === "grants.gov") title.insertAdjacentHTML("beforeend", '<span class="flag new">Federal, found automatically</span>');

  const amt = amountText(g);
  $(".g-meta", li).textContent = [g.funder, g.region, amt || "Amount varies"].join(", ");

  const chip = $(".chip", li);
  chip.textContent = g.status_label;
  chip.classList.add(`s-${g.status}`);
  $(".count", li).textContent = countdown(g);

  const dl = $(".facts", li);
  fact(dl, "Opens", g.open_date ? fmtDate(g.open_date) + (g.dates_estimated ? " (est.)" : "") : g.rolling ? "Year-round" : "Not announced");
  fact(dl, "Closes", g.close_date ? fmtDate(g.close_date) + (g.dates_estimated ? " (est.)" : "") : g.rolling ? "No deadline" : "Not announced");
  fact(dl, "Award", amt || "Varies");
  fact(dl, "Pays for", (g.focus || []).map((f) => FIT_LABEL_SHORT(f)).join("; "));
  fact(dl, "TNR fit", FIT_LABELS[g.tnr_fit]);
  fact(dl, "Open to", (g.eligible || []).map((e) => ELIGIBLE_LABELS[e] || e).join("; "));
  fact(dl, "Last verified", g.verified ? fmtDate(g.verified) : g.first_seen ? `Found ${fmtDate(g.first_seen)}` : "");

  const crit = $(".crit", li);
  if (g.criteria && g.criteria.length) {
    const ul = $("ul", crit);
    for (const c of g.criteria) { const x = document.createElement("li"); x.textContent = c; ul.appendChild(x); }
  } else crit.remove();

  const notes = [g.amount_note, g.notes].filter(Boolean).join(" ");
  if (notes) $(".notes", li).textContent = notes; else $(".notes", li).remove();

  $(".apply", li).href = g.url;
  const cal = $(".add-cal", li);
  if (g.status === "closed" || g.status === "rolling" || !(g.open_date || g.close_date)) cal.remove();
  else cal.addEventListener("click", () => downloadIcs(g));
  $(".copy-link", li).addEventListener("click", async () => {
    const url = `${location.origin}${location.pathname}#grant=${g.id}`;
    try { await navigator.clipboard.writeText(url); toast("Link copied"); }
    catch { prompt("Copy this link:", url); }
  });

  const head = $(".grant-head", li);
  const body = $(".grant-body", li);
  head.addEventListener("click", () => {
    const open = head.getAttribute("aria-expanded") === "true";
    head.setAttribute("aria-expanded", String(!open));
    body.hidden = open;
  });
  return li;
}

function renderList(data) {
  const list = $("#list");
  const items = filtered(data);
  list.replaceChildren(...items.map(renderRow));
  const tab = TABS.find((t) => t.id === state.tab);
  $("#result-count").textContent = items.length
    ? `Showing ${plural(items.length, "grant")}${state.tab === "all" ? "" : " in " + tab.label.toLowerCase()}.`
    : "";
  if (!items.length) {
    const li = document.createElement("li");
    li.className = "empty";
    const anyFilter = state.q || state.region || state.fit || state.amount;
    li.innerHTML = anyFilter
      ? `<strong>No grants match these filters.</strong><p>Clear the filters to see everything in this tab.</p><button class="btn" type="button">Clear filters</button>`
      : `<strong>Nothing in ${tab.label.toLowerCase()} right now.</strong><p>Check "Opening soon," or subscribe to the deadline calendar to hear when windows open.</p>`;
    const btn = $("button", li);
    if (btn) btn.addEventListener("click", clearFilters);
    list.appendChild(li);
  }
}

function clearFilters() {
  Object.assign(state, { q: "", region: "", fit: "", amount: 0 });
  $("#q").value = ""; $("#region").value = ""; $("#fit").value = ""; $("#amount").value = "0";
  syncHash();
  renderList(state.data);
}

function openGrant(id) {
  const g = state.data.grants.find((x) => x.id === id);
  if (!g) return;
  const tab = TABS.find((t) => t.id !== "all" && t.match(g));
  state.tab = tab ? tab.id : "all";
  Object.assign(state, { q: "", region: "", fit: "", amount: 0 });
  $("#q").value = ""; $("#region").value = ""; $("#fit").value = ""; $("#amount").value = "0";
  renderTabs(state.data);
  renderList(state.data);
  const li = document.getElementById(`g-${id}`);
  if (!li) return;
  const head = $(".grant-head", li);
  head.setAttribute("aria-expanded", "true");
  $(".grant-body", li).hidden = false;
  li.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  head.focus({ preventScroll: true });
}

/* ------------------------------------------------------------ URL state */
function syncHash() {
  const p = new URLSearchParams();
  if (state.tab !== defaultTab(state.data)) p.set("tab", state.tab);
  if (state.q) p.set("q", state.q);
  if (state.region) p.set("where", state.region);
  if (state.fit) p.set("fit", state.fit);
  if (state.amount) p.set("min", state.amount);
  const h = p.toString();
  history.replaceState(null, "", h ? `#${h}` : location.pathname + location.search);
}
function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  if (p.get("grant")) return p.get("grant");
  if (TABS.some((t) => t.id === p.get("tab"))) state.tab = p.get("tab");
  state.q = p.get("q") || "";
  state.region = p.get("where") || "";
  state.fit = p.get("fit") || "";
  state.amount = Number(p.get("min") || 0);
  return null;
}
function defaultTab(data) {
  const c = data.counts;
  if (c.open + c.closing_soon) return "open";
  if (c.upcoming) return "upcoming";
  return "all";
}

/* ------------------------------------------------------------ boot */
function setupFilters(data) {
  const regions = [...new Set(data.grants.map((g) => g.region))].filter((r) => r !== "National").sort();
  const sel = $("#region");
  sel.insertAdjacentHTML("beforeend", `<option value="__national">National programs only</option>`);
  for (const r of regions) {
    const o = document.createElement("option"); o.value = r; o.textContent = r; sel.appendChild(o);
  }
  $("#q").value = state.q; sel.value = state.region; $("#fit").value = state.fit; $("#amount").value = String(state.amount);

  let timer;
  $("#q").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.q = e.target.value; syncHash(); renderList(data); }, 120);
  });
  sel.addEventListener("change", (e) => { state.region = e.target.value; syncHash(); renderList(data); });
  $("#fit").addEventListener("change", (e) => { state.fit = e.target.value; syncHash(); renderList(data); });
  $("#amount").addEventListener("change", (e) => { state.amount = Number(e.target.value); syncHash(); renderList(data); });
}

function start(data) {
  state.data = data;
  state.tab = defaultTab(data);
  const grantId = readHash();
  renderHero(data);
  renderAlerts(data);
  renderTimeline(data);
  setupFilters(data);
  renderTabs(data);
  renderList(data);
  renderFooter(data);
  if (grantId) openGrant(grantId);
  window.addEventListener("hashchange", () => {
    const id = new URLSearchParams(location.hash.slice(1)).get("grant");
    if (id) openGrant(id);
  });
}

async function boot() {
  if (window.__GRANTS__) return start(window.__GRANTS__);
  try {
    const res = await fetch("data/grants.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(res.status);
    start(await res.json());
  } catch (err) {
    $("#list").innerHTML = `<li class="empty"><strong>The grant list didn't load.</strong><p>Refresh the page. If it keeps happening, the daily build may have failed; check the repository's Actions tab.</p></li>`;
  }
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
else boot();
