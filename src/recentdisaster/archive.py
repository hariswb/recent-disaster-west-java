"""Every incident the monitor has published, kept after it leaves the 24-hour window,
for the weekly and monthly recaps.

Files (served with the dashboard):
    data/archive/YYYY-MM.json            incidents by the WIB month of their first report (the
                                         archive itself: what the next run reads)
    data/archive/index.json              months on file, their counts and versions
    data/archive/page/YYYY-MM.json       what the dashboard loads for a month: the incidents
                                         without sources and bookkeeping (a third of the bytes)
    data/archive/sources/YYYY-MM/X.json  the sources to show, by the first character X of the
                                         id: a case page loads one sixteenth of a month's links
Each month's `v` in index.json changes whenever its archive file does, so the dashboard can
keep a month in its cache until then.

Each run owns the sources inside its window. An incident is merged with the archived
entries it shares a source with; the merged entry keeps the oldest entry's id and its
sources from before the window, plus this run's. An archived source inside the window
that no incident of this run claims was dropped (re-extracted as no incident, or split
into another cluster), so it leaves the archive too.

One stray report in a cluster must not chain two events for good (a Dramaga poisoning
sharing one source with a Cirebon one became one 224-report entry). So an incident only
merges with an entry it shares STRONG sources with, or that is about the same event as
far as the archive can tell: same regency, related category, no other kecamatan. The
sources it shares with any other entry move to it; that entry keeps the rest.

`refs` holds every source as a short url hash and its time (matching, counts); `sources`
keeps at most MAX_SOURCES links to show, publisher links before Google News ones, which
are long and make up most sources. `ref_victims` holds the victim counts each source gave
(sources giving none are left out); `victims` is recombined from it whenever `refs`
changes, so a misread report that left the archive takes its count with it.

A follow-up story often shares no source with the incident it follows (a story two days
on is never in the same 24-hour window as the first reports). An incident sharing no
source is linked to an archived one instead when it is in the same regency, of a related
category, not in another kecamatan, reported within FOLLOW_UP of it, and its headlines
share two rare words with the archived one's `words` (the words its latest headlines have
in common).
"""

import hashlib
import itertools
import json
import logging
import shutil
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from recentdisaster.cluster import family, past_fields, title_tokens, weather_pair
from recentdisaster.config import ARCHIVE_DIR, WIB
from recentdisaster.normalize import canonical_url
from recentdisaster.rules import gazetteer
from recentdisaster.victims import combine

log = logging.getLogger(__name__)

MAX_SOURCES = 8
# Reports stay in the cache for 48 hours, so an incident's entry is at most this old.
_LOOKBACK = timedelta(days=3)
FOLLOW_UP = timedelta(days=4)
STRONG = 3
_RARE = 2  # a rare word is in the headlines of at most this many regencies that week


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s)


def _month(s: str | datetime) -> str:
    return (_t(s) if isinstance(s, str) else s).astimezone(WIB).strftime("%Y-%m")


def _ref(url: str) -> str:
    return hashlib.sha1(canonical_url(url).encode()).hexdigest()[:12]


def _shown(sources: list[dict]) -> list[dict]:
    pick = sorted(sources, key=lambda s: ("news.google.com" in s["url"], _t(s["published"])))[:MAX_SOURCES]
    return sorted(pick, key=lambda s: _t(s["published"]))


def _finish(e: dict, refs: dict[str, str], sources: list[dict], victims: dict[str, dict]) -> dict:
    times = sorted(refs.values(), key=_t)
    e["refs"] = dict(sorted(refs.items(), key=lambda kv: _t(kv[1])))
    e["ref_victims"] = {h: victims[h] for h in e["refs"] if h in victims}
    e["victims"] = combine([e["ref_victims"].get(h, {}) for h in e["refs"]], e["category"])
    uniq: dict[str, dict] = {}
    for s in sources:
        if (h := _ref(s["url"])) in refs:
            uniq.setdefault(h, s)
    e["sources"] = _shown(list(uniq.values()))
    e["report_count"] = len(refs)
    e["first_reported"], e["last_reported"] = times[0], times[-1]
    e.update(past_fields(e.get("event_time"), e["first_reported"]))
    return e


def _words(titles: list[str]) -> list[str]:
    """Words in at least a third of the headlines: what they are about."""
    counts = Counter(w for t in titles for w in title_tokens(t))
    return sorted(w for w, n in counts.items() if 3 * n >= len(titles))


def _entry(inc: dict) -> dict:
    """What a recap needs: no confidence, no per-source headline."""
    e = {k: v for k, v in inc.items() if k not in ("confidence", "sources")}
    e["words"] = _words([s["title"] for s in inc["sources"]])
    sources = [{k: v for k, v in s.items() if k not in ("title", "victims")} for s in inc["sources"]]
    victims = {_ref(s["url"]): s["victims"] for s in inc["sources"] if s.get("victims")}
    return _finish(e, {_ref(s["url"]): s["published"] for s in sources}, sources, victims)


def _merge(inc: dict, olds: list[dict], cutoff: datetime) -> dict:
    e = _entry(inc)
    if not olds:
        return e
    olds = sorted(olds, key=lambda o: _t(o["first_reported"]))
    e["id"] = olds[0]["id"]  # links shared earlier keep working
    before = {h: t for o in olds for h, t in o["refs"].items() if _t(t) < cutoff}
    if not before:
        return e  # every report is in this run's window: this run's version stands
    e["event_time"] = e.get("event_time") or next((o["event_time"] for o in olds if o.get("event_time")), None)
    seen = {(x["type"], x.get("name")) for x in e["affected_entities"]}
    e["affected_entities"] = (e["affected_entities"] + [
        x for o in olds for x in o["affected_entities"] if (x["type"], x.get("name")) not in seen])[:10]
    victims = {h: v for o in olds for h, v in o["ref_victims"].items() if h in before} | e["ref_victims"]
    return _finish(e, {**before, **e["refs"]}, [*e["sources"], *(s for o in olds for s in o["sources"])], victims)


def _load(root: Path, month: str) -> list[dict]:
    p = root / f"{month}.json"
    return json.loads(p.read_text())["incidents"] if p.exists() else []


def _dump(month: str, entries: list[dict]) -> str:
    """One incident per line: readable diffs in the data commits."""
    rows = ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in entries)
    return f'{{"month":"{month}","incidents":[\n{rows}\n]}}\n'


def _compatible(e: dict, inc: dict) -> bool:
    """Could be one event: no other regency or kecamatan, related category."""
    gaz = gazetteer()
    a, b = gaz.base(e.get("kab_kota")), gaz.base(inc.get("kab_kota"))
    if a and b and a != b:
        return False
    if family(e["category"]) != family(inc["category"]) and not weather_pair(e["category"], inc["category"]):
        return False
    # two warehouse fires in one regency
    return not (e.get("kecamatan") and inc.get("kecamatan") and e["kecamatan"].lower() != inc["kecamatan"].lower())


class _FollowUps:
    """Archived entries a source-less incident may follow up: in the same, known regency."""

    def __init__(self, alive: dict[int, dict], cutoff: datetime):
        gaz = gazetteer()
        self.cutoff = cutoff
        self.base = {n: gaz.base(e.get("kab_kota")) for n, e in alive.items()}
        self.bases: dict[str, set] = {}
        for n, e in alive.items():
            if _t(e["last_reported"]) >= cutoff - 2 * FOLLOW_UP:  # "tambang" is news somewhere every month
                for w in e.get("words", ()):
                    self.bases.setdefault(w, set()).add(self.base[n])

    def find(self, inc: dict, alive: dict[int, dict], touched: set[int]) -> tuple[int, list[str]] | None:
        """The entry `inc` follows up, and the rare words they share."""
        first = _t(inc["first_reported"])
        words = {w for s in inc["sources"] for w in title_tokens(s["title"])}
        best = None
        for n, e in alive.items():
            if n in touched or not inc.get("kab_kota") or self.base.get(n) != gazetteer().base(inc["kab_kota"]):
                continue
            if not _compatible(e, inc):
                continue
            last = max((_t(t) for t in e["refs"].values() if _t(t) < self.cutoff), default=None)
            if last is None or not timedelta(0) <= first - last <= FOLLOW_UP:
                continue
            rare = [w for w in words & set(e.get("words", ())) if len(self.bases.get(w, ())) <= _RARE]
            if len(rare) >= 2 and (best is None or (len(rare), last) > best[0]):
                best = (len(rare), last), n, rare
        return best and best[1:]


def update(incidents: list[dict], now: datetime, cutoff: datetime, root: Path = ARCHIVE_DIR) -> dict[str, str]:
    """Fold this run's incidents into the archive. Returns run id -> archive id."""
    months = {_month(now - _LOOKBACK), _month(now)}
    alive = dict(enumerate(e for m in sorted(months) for e in _load(root, m)))
    owner = {h: n for n, e in alive.items() for h in e["refs"]}
    follow_ups = _FollowUps(alive, cutoff)
    fresh = itertools.count(len(alive))
    ids: dict[str, str] = {}
    touched: set[int] = set()
    # Incidents sharing a source with the archive claim their entries before any follow-up is linked.
    claimed = {n for inc in incidents for s in inc["sources"] if (n := owner.get(_ref(s["url"]))) is not None}
    for inc in incidents:
        shared = Counter(n for s in inc["sources"] if (n := owner.get(_ref(s["url"]))) in alive)
        hits = sorted(n for n, k in shared.items() if k >= STRONG or _compatible(alive[n], inc))
        if not hits and (found := follow_ups.find(inc, alive, touched | claimed)):
            hits = [found[0]]
            log.info("follow-up: %r -> %r %s", inc["title"], alive[hits[0]]["title"], found[1])
        e = _merge(inc, [alive.pop(n) for n in hits], cutoff)
        if not hits and any(o["id"] == e["id"] for o in alive.values()):
            # Same category|kab|kec|date as an archived, unrelated incident.
            e["id"] = hashlib.sha1(f"{e['id']}|{inc['sources'][0]['url']}".encode()).hexdigest()[:10]
        n = next(fresh)
        alive[n] = e
        touched.add(n)
        owner.update(dict.fromkeys(e["refs"], n))
        ids[inc["id"]] = e["id"]
    for n in [n for n in alive if n not in touched]:
        e = alive[n]
        kept = {h: t for h, t in e["refs"].items() if _t(t) < cutoff}
        if len(kept) == len(e["refs"]):
            continue
        if kept:
            alive[n] = _finish(e, kept, e["sources"], e["ref_victims"])
        else:
            del alive[n]

    by_month: dict[str, list[dict]] = {m: [] for m in months}
    for e in alive.values():
        by_month.setdefault(_month(e["first_reported"]), []).append(e)
    root.mkdir(parents=True, exist_ok=True)
    for month, entries in by_month.items():
        p = root / f"{month}.json"
        if entries:
            text = _dump(month, sorted(entries, key=lambda e: (_t(e["first_reported"]), e["id"])))
            if not p.exists() or p.read_text() != text:
                p.write_text(text)
        elif p.exists():
            p.unlink()
    _write_index(root, now)
    return ids


_BOOKKEEPING = ("refs", "ref_victims", "sources")


def _write(p: Path, text: str) -> None:
    if not p.exists() or p.read_text() != text:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def _write_page(root: Path, month: str, entries: list[dict]) -> None:
    _write(root / "page" / f"{month}.json",
           _dump(month, [{k: v for k, v in e.items() if k not in _BOOKKEEPING} for e in entries]))
    shards: dict[str, dict] = {}
    for e in entries:
        shards.setdefault(e["id"][0], {})[e["id"]] = e["sources"]
    folder = root / "sources" / month
    for p in folder.glob("*.json"):
        if p.stem not in shards:
            p.unlink()
    for c, by_id in shards.items():
        rows = ",\n".join(f"{json.dumps(i)}:{json.dumps(s, ensure_ascii=False, separators=(',', ':'))}" for i, s in sorted(by_id.items()))
        _write(folder / f"{c}.json", f"{{\n{rows}\n}}\n")


def _write_index(root: Path, now: datetime) -> None:
    months = []
    for p in sorted(root.glob("????-??.json")):
        text = p.read_text()
        entries = json.loads(text)["incidents"]
        _write_page(root, p.stem, entries)
        first = min((e["first_reported"] for e in entries), key=_t)
        months.append({"month": p.stem, "incidents": len(entries), "first_reported": first,
                       "v": hashlib.sha1(text.encode()).hexdigest()[:10]})
    have = {m["month"] for m in months}
    for p in [*(root / "page").glob("*.json"), *(root / "sources").glob("*")]:
        if p.stem not in have:  # a month whose last incident left the archive
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    index = {"updated_at": now.isoformat(timespec="seconds"), "months": months}
    (root / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n")
