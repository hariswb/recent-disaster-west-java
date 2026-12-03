// L1 Topik: one psychosocial lens — its numbers, kinds of events, and cases.
import { LENS, catLabel, countBy, esc, lensIcon, lensOf, nf, totals } from "../model.js";
import { caseBrowser } from "../list.js";
import { analysisDays, analysisSection, barChart, contentNote, crumbs, figures, href } from "../ui.js";

export function topic({ data, list, params, query }) {
  const lens = LENS[params.lens];
  if (!lens) return null;
  const inLens = list.filter((i) => lensOf(i.category).key === lens.key);
  const kat = query.get("kat") || "";
  const self = `/topik/${lens.key}`;
  const keep = { wil: query.get("wil") || "", q: query.get("q") || "" };
  const browser = caseBrowser(data, inLens, { query, clear: href(self), link: [href("/peta", { lensa: lens.key }), "Lihat di peta"],
    empty: "Tidak ada laporan untuk topik ini dalam 24 jam terakhir." });

  const catCounts = new Map(countBy(inLens, (i) => i.category));
  const catRows = [...new Set([...lens.cats, ...catCounts.keys()])]
    .map((c) => ({ c, n: catCounts.get(c) || 0 }))
    .sort((a, b) => b.n - a.n)
    .map(({ c, n }) => ({ label: catLabel(data, c), value: n, lens: lens.key, pressed: kat === c, scroll: "h-kasus",
      link: href(self, { ...keep, kat: kat === c ? "" : c }) }));

  const html = `
  <header class="band" style="--ld:var(--d-${lens.key})">
    ${crumbs([["Ringkasan", "#/"], [lens.label]])}
    <p class="eyebrow">${lensIcon(lens, 18)} Topik</p>
    <h1 tabindex="-1">${esc(lens.label)}</h1>
    <p class="lede">${esc(lens.desc)}</p>
  </header>
  ${lens.sensitive ? contentNote() : ""}

  <section class="sec stats" aria-labelledby="h-total">
    <h2 id="h-total" class="count-head"><b>${nf.format(inLens.length)}</b> insiden</h2>
    ${figures(totals(inLens))}
    <h2 class="sub">Jenis kejadian</h2>
    ${barChart(catRows, { label: "Jumlah insiden menurut jenis kejadian" })}
  </section>

  ${browser.html}

  ${analysisSection(data, (data.analysis || []).filter((a) => lensOf(a.category).key === lens.key && (!kat || a.category === kat)), {
    title: `Analisis${kat ? ` <span class="ana-scope">· ${esc(catLabel(data, kat))}</span>` : ""}`,
    note: `Kajian dan pendapat pakar tentang ${esc(kat ? catLabel(data, kat).toLowerCase() : "topik ini")} di Jawa Barat, ${analysisDays(data)} hari terakhir.`,
  })}`;

  return {
    title: lens.label,
    html,
    share: { kind: "topic", lens, list: inLens, filtered: browser.shown, kat, wil: keep.wil },
    filters: { keys: browser.keys },
    browser,
  };
}
