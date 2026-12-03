// L1 Semua kasus: every incident of the last 24 hours, in the shared case list.
import { LENS, nf } from "../model.js";
import { caseBrowser } from "../list.js";
import { crumbs, href } from "../ui.js";

export function cases({ data, list, query }) {
  const browser = caseBrowser(data, list, { query, lenses: true, clear: href("/kasus"), heading: "Daftar kasus",
    empty: "Belum ada insiden dalam periode ini." });
  const lensKey = LENS[query.get("lensa")] ? query.get("lensa") : "";

  const html = `
  <header class="band">
    ${crumbs([["Ringkasan", "#/"], ["Semua kasus"]])}
    <h1 tabindex="-1">Semua kasus</h1>
    <p class="lede">${nf.format(list.length)} insiden dalam ${data.window_hours} jam terakhir</p>
  </header>
  ${browser.html}`;

  return {
    title: "Semua kasus",
    html,
    share: { kind: "list", lens: lensKey ? LENS[lensKey] : null, list: browser.shown, kat: query.get("kat") || "", wil: query.get("wil") || "" },
    filters: { keys: browser.keys, lensParam: "lensa" },
    browser,
  };
}
