// Small HTML building blocks shared by the views.
import { LENSES, PAST_LABEL, TZ, ago, catLabel, esc, impactText, lensIcon, lensOf, nf, shortKab, wibMonth } from "./model.js";

const CHEVRON = '<svg class="chev" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';

export function href(path, query = {}) {
  const q = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== "" && v != null && v !== false));
  const s = q.toString();
  return `#${path}${s ? `?${s}` : ""}`;
}

export function crumbs(items) {
  return `<nav class="crumbs" aria-label="Lokasi halaman"><ol>${items.map(([label, link], n) =>
    n === items.length - 1
      ? `<li><span aria-current="page">${esc(label)}</span></li>`
      : `<li><a href="${link}">${esc(label)}</a></li>`).join("")}</ol></nav>`;
}

export function sectionHead(id, title, more) {
  return `<div class="sec-head"><h2 id="${id}">${title}</h2>${more ? `<a class="pill" href="${more[0]}">${esc(more[1])}</a>` : ""}</div>`;
}

// Plain figures row: big number + label, no cards.
const FIG_LABEL = { dead: "meninggal", injured: "luka / dirawat", missing: "hilang", displaced: "mengungsi" };
export function figures(t, keys = ["dead", "injured", "missing", "displaced"]) {
  return `<dl class="figures">${keys.map((k) =>
    `<div class="fig${t[k] ? "" : " zero"}${k === "dead" && t[k] ? " dead" : ""}"><dt>${FIG_LABEL[k]}</dt><dd>${nf.format(t[k] || 0)}</dd></div>`).join("")}</dl>`;
}

// Horizontal bar chart; rows = [{label, value, link?, lens?, icon?, pressed?}]. Values are direct-labelled.
export function barChart(rows, { label, unit = "insiden" } = {}) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return `<ul class="chart" aria-label="${esc(label || "")}">${rows.map((r) => {
    const w = r.value ? Math.max(1.5, (r.value / max) * 100) : 0;
    const inner = `<span class="chart-label">${r.icon || ""}<span>${esc(r.label)}</span></span>
      <span class="chart-track" aria-hidden="true"><span class="chart-fill" style="width:${w}%;${r.lens ? `--lc:var(--l-${r.lens})` : ""}"></span></span>
      <span class="chart-value">${nf.format(r.value)}<span class="sr-only"> ${unit}</span></span>`;
    return `<li style="${r.lens ? `--lc:var(--l-${r.lens})` : ""}">${r.link
      ? `<a class="chart-row" href="${r.link}"${r.scroll ? ` data-scroll="${r.scroll}"` : ""}${r.pressed ? ` aria-current="true"` : ""}>${inner}</a>`
      : `<div class="chart-row">${inner}</div>`}</li>`;
  }).join("")}</ul>`;
}

// Column chart for a daily count: one accent series, so no legend. Columns carry their full value in a
// hover title and in screen-reader text; only `showValue` columns print it. rows = [{value, tick, full, showValue, future}].
export function columnChart(rows, { label, dense = false } = {}) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return `<ol class="cols${dense ? " dense" : ""}" aria-label="${esc(label || "")}" style="--n:${rows.length}">${rows.map((r) =>
    `<li class="col${r.future ? " future" : ""}" title="${esc(r.full)}">
      <span class="col-v"${r.showValue ? "" : " hidden"} aria-hidden="true">${r.future ? "" : nf.format(r.value)}</span>
      <span class="col-bar" style="height:${r.value ? Math.max(3, (r.value / max) * 100) : 0}%" aria-hidden="true"></span>
      <span class="col-t" aria-hidden="true">${esc(r.tick || "")}</span>
      <span class="sr-only">${esc(r.full)}</span>
    </li>`).join("")}</ol>`;
}

// Solid topic card: icon, name, and its two largest victim figures. Nothing else.
const CARD_LABEL = { dead: "meninggal", injured: "luka", missing: "hilang", displaced: "mengungsi" };
export function lensCard(l, count, t) {
  const top = Object.keys(CARD_LABEL).filter((k) => t[k]).sort((a, b) => t[b] - t[a]).slice(0, 2)
    .map((k) => `${nf.format(t[k])} ${CARD_LABEL[k]}`).join(" · ");
  return `<li><a class="topic${count ? "" : " quiet"}" href="#/topik/${l.key}" style="--ld:var(--d-${l.key})">
    <span class="topic-icon">${lensIcon(l, 22)}</span>
    <span class="topic-name">${esc(l.label)}</span>
    <span class="topic-count">${!count ? "Tidak ada laporan" : top || "Belum ada laporan korban"}</span>
    ${CHEVRON}
  </a></li>`;
}

// Link to a case; archived ones (recaps) name their month file.
export function caseHref(i, archived = false) {
  return href(`/kasus/${i.id}`, { arsip: archived && wibMonth(i.first_reported) });
}

export function pastTag(i) {
  return i.past ? `<span class="tag past">${PAST_LABEL}</span>` : "";
}

// "25 Nov" or "25–30 Nov": the days a case was in the news (WIB).
const fmtD = (iso, o) => new Intl.DateTimeFormat("id-ID", { timeZone: TZ, ...o }).format(new Date(iso));
function newsDays(i) {
  const a = fmtD(i.first_reported, { day: "numeric", month: "short" });
  const b = fmtD(i.last_reported, { day: "numeric", month: "short" });
  if (a === b) return a;
  const sameMonth = fmtD(i.first_reported, { month: "short" }) === fmtD(i.last_reported, { month: "short" });
  return `${sameMonth ? fmtD(i.first_reported, { day: "numeric" }) : a}–${b}`;
}

// Case list row. `detail` adds the impact line and when it was in the news; the overview keeps rows
// to title + meta. A case merged from several reports says how many ("6 berita").
export function caseRow(data, i, { detail = false, archived = false, now = new Date() } = {}) {
  const l = lensOf(i.category);
  const impact = detail ? impactText(i) : "";
  const when = archived ? newsDays(i) : ago(i.last_reported, now);
  const n = i.report_count || i.sources?.length || 1;
  return `<li><a class="case-row" href="${esc(caseHref(i, archived))}" style="--lc:var(--l-${l.key})">
    <span class="case-body">
      <span class="case-meta">${lensIcon(l, 16)}<span>${esc(catLabel(data, i.category))} · ${esc(shortKab(i.kab_kota) || "Jawa Barat")}</span>${detail ? `<span class="muted">· ${esc(when)}</span>` : ""}${pastTag(i)}</span>
      <span class="case-title">${esc(i.title)}</span>
      ${impact || (detail && n > 1) ? `<span class="case-impact">${impact ? `<span>${esc(impact)}</span>` : ""}${detail && n > 1 ? `<span class="case-n">${nf.format(n)} berita</span>` : ""}</span>` : ""}
    </span>${CHEVRON}
  </a></li>`;
}

export function caseList(data, list, { detail = false, archived = false, empty = "Tidak ada kasus yang cocok." } = {}) {
  const now = new Date();
  return list.length ? `<ul class="cases">${list.map((i) => caseRow(data, i, { detail, archived, now })).join("")}</ul>`
    : `<p class="empty">${esc(empty)}</p>`;
}

// Styled to match the chips; the chevron is our own so it follows the theme colours.
const CARET = '<svg class="caret" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
export function select(id, label, options, value) {
  return `<label class="field" for="${id}"><span>${esc(label)}</span><span class="select"><select id="${id}">${options.map(([v, l]) =>
    `<option value="${esc(v)}"${v === value ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>${CARET}</span></label>`;
}

export function lensChips(counts, value) {
  return `<div class="chips" role="group" aria-label="Topik">
    <button type="button" class="chip" id="lens-all" data-lens="" aria-pressed="${!value}">Semua</button>
    ${LENSES.filter((l) => counts[l.key] || l.key === value).map((l) =>
      `<button type="button" class="chip" id="lens-${l.key}" data-lens="${l.key}" aria-pressed="${value === l.key}" style="--lc:var(--l-${l.key})">${lensIcon(l, 16)}${esc(l.short)} <span class="n">${counts[l.key] || 0}</span></button>`).join("")}
  </div>`;
}

// Verified expert analysis and research, shown where its scope matches the page: after a topic's
// cases, in a recap of the period it was published in, and as one related card on a case.
const KIND_LABEL = { riset: "Riset", pendapat_pakar: "Pendapat pakar", kajian_lembaga: "Kajian lembaga" };
const ANA_SHOWN = 4;
const fmtDay = (iso) => new Intl.DateTimeFormat("id-ID", { timeZone: TZ, day: "numeric", month: "short" }).format(new Date(iso));

function analysisItem(data, a) {
  const who = (a.experts || []).map((e) => e.affiliation ? `${e.name} (${e.affiliation})` : e.name).join("; ");
  return `<li class="ana">
    <p class="ana-meta"><span class="ana-kind">${esc(KIND_LABEL[a.kind] || "Analisis")}</span>${esc(catLabel(data, a.category))} · ${esc(fmtDay(a.published))}</p>
    <a class="ana-title" href="${esc(a.url)}" target="_blank" rel="noopener">${esc(a.title)}<span class="sr-only"> (tab baru)</span></a>
    <p class="ana-finding">${esc(a.finding)}</p>
    <p class="ana-who">${who ? `${esc(who)} · ` : ""}${esc(a.source)}</p>
    ${a.evidence ? `<details class="ana-quote"><summary>Kutipan dari artikel</summary><blockquote>${esc(a.evidence)}</blockquote></details>` : ""}
  </li>`;
}

// Nothing to show, no section: an empty box only says the page has a gap.
export function analysisSection(data, list, { id = "h-ana", title = "Analisis", note }) {
  if (!list.length) return "";
  const items = (xs) => `<ul class="ana-list">${xs.map((a) => analysisItem(data, a)).join("")}</ul>`;
  return `<section class="sec ana-sec" aria-labelledby="${id}">
    <h2 id="${id}">${title}</h2>
    <p class="ana-note">${note} Diseleksi dan diverifikasi otomatis; baca sumber aslinya.</p>
    ${items(list.slice(0, ANA_SHOWN))}
    ${list.length > ANA_SHOWN ? `<details class="ana-more"><summary>Tampilkan ${nf.format(list.length - ANA_SHOWN)} lainnya</summary>
      ${items(list.slice(ANA_SHOWN))}</details>` : ""}
  </section>`;
}

export const analysisDays = (data) => data.analysisDays || 30;

export function contentNote() {
  return `<p class="note" role="note"><strong>Catatan konten:</strong> memuat kasus kekerasan. Nama penyintas tidak ditampilkan.</p>`;
}
