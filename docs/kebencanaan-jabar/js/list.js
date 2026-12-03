// The case list used on every page that lists cases (Semua kasus, Topik, Rekap): filters that stay
// in view, then the cases grouped by impact tier, newest first inside a tier. A big low tier folds
// into one row per kind of event. Rows are built only for what is open: the first few of each tier,
// more on request, a folded kind when it is opened.
import { LENSES, TIERS, ZONES, catLabel, countBy, esc, inWilayah, lensOf, matches, nf, shortKab, tierOf, zoneOf } from "./model.js";
import { caseRow, contentNote, lensChips, sectionHead, select } from "./ui.js";

const FIRST = 5; // rows of a tier shown before "Tampilkan lagi"
const STEP = 20;
const FOLD = 12; // a lower tier with more cases than this folds into one row per kind of event
const FOLDING = new Set(["rusak", "nol"]);

const newest = (a, b) => b.last_reported.localeCompare(a.last_reported);

function wilayahSelect(list, wil) {
  const n = new Map(countBy(list, (i) => i.kab_kota));
  const zoneN = (z) => z.kabs.reduce((s, k) => s + (n.get(k) || 0), 0);
  const groups = ZONES.filter((z) => zoneN(z)).map((z) => `<optgroup label="${esc(z.label)}">
      <option value="zona:${z.key}"${wil === `zona:${z.key}` ? " selected" : ""}>Semua ${esc(z.label)} (${nf.format(zoneN(z))})</option>
      ${z.kabs.filter((k) => n.get(k)).map((k) => `<option value="${esc(k)}"${wil === k ? " selected" : ""}>${esc(shortKab(k))} (${nf.format(n.get(k))})</option>`).join("")}
    </optgroup>`).join("");
  const other = [...n.keys()].filter((k) => !zoneOf(k));
  return `<label class="field" for="f-wil"><span>Wilayah</span><span class="select"><select id="f-wil">
    <option value="">Semua wilayah</option>${groups}
    ${other.map((k) => `<option value="${esc(k)}"${wil === k ? " selected" : ""}>${esc(shortKab(k))} (${nf.format(n.get(k))})</option>`).join("")}
  </select><svg class="caret" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></span></label>`;
}

function searchField(q) {
  return `<label class="field search" for="f-q"><span>Cari</span>
    <input id="f-q" type="search" value="${esc(q)}" placeholder="Judul, kecamatan, desa" autocomplete="off" enterkeyhint="search"></label>`;
}

// `list`: the page's cases (one topic, one period...). `query`: the page's URL query.
// `lenses`: offer topic chips (pages that span topics). `clear`: link that drops the filters.
export function caseBrowser(data, list, { query, archived = false, lenses = false, clear, heading = "Kasus", id = "h-kasus", link, empty }) {
  const lensKey = lenses && LENSES.some((l) => l.key === query.get("lensa")) ? query.get("lensa") : "";
  const kat = query.get("kat") || "";
  const wil = query.get("wil") || "";
  const q = query.get("q") || "";
  const inLens = list.filter((i) => !lensKey || lensOf(i.category).key === lensKey);
  const shown = inLens.filter((i) => (!kat || i.category === kat) && inWilayah(i, wil) && matches(i, q));
  const filtered = Boolean(lensKey || kat || wil || q);

  const groups = new Map(); // "tier" or "tier|category" -> cases, newest first
  const tiers = TIERS.map((t) => ({ t, items: shown.filter((i) => tierOf(i) === t).sort(newest) })).filter((x) => x.items.length);
  for (const { t, items } of tiers) {
    groups.set(t.key, items);
    for (const [c] of countBy(items, (i) => i.category)) groups.set(`${t.key}|${c}`, items.filter((i) => i.category === c));
  }

  const rows = (items) => items.map((i) => caseRow(data, i, { detail: true, archived })).join("");
  const moreBtn = (key, from) => {
    const left = groups.get(key).length - from;
    return left > 0 ? `<button type="button" class="more-btn" data-more="${esc(key)}" data-from="${from}">Tampilkan ${nf.format(Math.min(STEP, left))} lagi${left > STEP ? ` <span class="muted">dari ${nf.format(left)}</span>` : ""}</button>` : "";
  };

  const tierBlock = ({ t, items }) => {
    const fold = FOLDING.has(t.key) && items.length > FOLD;
    const body = fold
      ? `<ul class="digest">${countBy(items, (i) => i.category).map(([c, n]) => {
          const kabs = new Set(groups.get(`${t.key}|${c}`).map((i) => i.kab_kota).filter(Boolean)).size;
          return `<li><details class="dig" data-lazy="${esc(`${t.key}|${c}`)}">
            <summary><span class="dig-name">${esc(catLabel(data, c))}</span>
              <span class="dig-n">${nf.format(n)} kasus${kabs > 1 ? ` · ${nf.format(kabs)} kab/kota` : ""}</span></summary>
            <ul class="cases"></ul>
          </details></li>`;
        }).join("")}</ul>`
      : `<ul class="cases">${rows(items.slice(0, FIRST))}</ul>${moreBtn(t.key, FIRST)}`;
    return `<section class="tier" aria-labelledby="t-${t.key}">
      <h3 class="tier-h" id="t-${t.key}">${esc(t.label)} <span class="tier-n">${nf.format(items.length)}</span></h3>
      ${t.note ? `<p class="tier-note">${esc(t.note)}</p>` : ""}
      ${body}
    </section>`;
  };

  const counts = Object.fromEntries(LENSES.map((l) => [l.key, list.filter((i) => lensOf(i.category).key === l.key).length]));
  const cats = countBy(inLens, (i) => i.category);
  const nothing = !list.length
    ? `<p class="empty">${esc(empty || "Belum ada kasus tercatat.")}</p>`
    : `<div class="empty"><p>Tidak ada kasus yang cocok dengan saringan.</p>${clear ? `<p><a class="btn" href="${clear}">Hapus saringan</a></p>` : ""}</div>`;

  const html = `<section class="sec browse" aria-labelledby="${id}">
    ${sectionHead(id, `${heading} <span class="count">${nf.format(shown.length)}</span>`, link)}
    ${list.length ? `<div class="browse-bar">
      ${lenses ? lensChips(counts, lensKey) : ""}
      <div class="filters">
        ${select("f-kat", "Jenis", [["", "Semua jenis"], ...cats.map(([c, n]) => [c, `${catLabel(data, c)} (${nf.format(n)})`])], kat)}
        ${wilayahSelect(inLens, wil)}
        ${searchField(q)}
      </div>
    </div>` : ""}
    ${shown.some((i) => lensOf(i.category).sensitive) ? contentNote() : ""}
    ${shown.length ? tiers.map(tierBlock).join("") : nothing}
    ${filtered && shown.length && clear ? `<p class="clear-line"><a href="${clear}">Hapus saringan</a></p>` : ""}
  </section>`;

  return {
    html,
    shown,
    keys: { "f-kat": "kat", "f-wil": "wil" },
    // "Tampilkan N lagi": the next rows go before the button, which then counts what is left.
    more(btn) {
      const key = btn.dataset.more;
      const from = Number(btn.dataset.from);
      const items = groups.get(key);
      if (!items) return;
      btn.previousElementSibling.insertAdjacentHTML("beforeend", rows(items.slice(from, from + STEP)));
      const next = moreBtn(key, from + STEP);
      const focusTo = btn.previousElementSibling.children[from]?.querySelector("a");
      if (next) btn.outerHTML = next; else btn.remove();
      focusTo?.focus();
    },
    // A folded kind of event, opened for the first time.
    fill(details) {
      const key = details.dataset.lazy;
      const ul = details.querySelector("ul.cases");
      if (!ul || ul.childElementCount || !groups.get(key)) return;
      ul.innerHTML = rows(groups.get(key).slice(0, STEP));
      ul.insertAdjacentHTML("afterend", moreBtn(key, STEP));
    },
  };
}
