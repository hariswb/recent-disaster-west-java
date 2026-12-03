"""Rebuild the incident archive from the report cache committed to git.

Each data commit holds the run's cache (every report's extraction, the LLM's merge
verdicts) and its 24-hour snapshot. Re-clustering each commit's window with the current
code, oldest first, gives the archive today's rules would have built, without calling an
LLM: only merge verdicts already cached apply. The last commit's incidents replace the
current file's, with the archive's ids.

The archive starts at SINCE: the duplicate-report fixes (2fed2df, 23 Oct) first ran on
24 Oct 08:33 WIB, so incidents first reported from 24 Oct on were all clustered by them.

    uv run python scripts/backfill_archive.py
"""

import json
import subprocess
from datetime import datetime, timedelta

from recentdisaster import archive, rules
from recentdisaster.config import ARCHIVE_DIR, OUTPUT_PATH, ROOT, WIB
from recentdisaster.models import Report
from recentdisaster.pipeline import build_incidents
from recentdisaster.store import Cache

SINCE = datetime(2026, 10, 24, tzinfo=WIB)
CACHE = "data/cache/processed.json"
OUTPUT = "docs/kebencanaan-jabar/data/incidents.json"


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def runs():
    """(time, window, cache) of every run whose cache and snapshot were committed together."""
    for c in git("log", "--reverse", "--format=%H", "--", OUTPUT).stdout.split():
        snap, cache = git("show", f"{c}:{OUTPUT}"), git("show", f"{c}:{CACHE}")
        if snap.returncode or cache.returncode:
            continue
        snap = json.loads(snap.stdout)
        raw = json.loads(cache.stdout)
        yield (datetime.fromisoformat(snap["generated_at"]), timedelta(hours=snap.get("window_hours", 24)),
               Cache(reports={u: Report.model_validate(r) for u, r in raw.get("reports", {}).items()},
                     merges=raw.get("merges", {})))


def main() -> None:
    for p in ARCHIVE_DIR.glob("*.json"):
        p.unlink()
    gaz = rules.gazetteer()
    n, now, incidents, ids = 0, None, [], {}
    for now, window, cache in runs():
        if now < SINCE:
            continue
        cutoff = now - window
        incidents = [i for i in build_incidents(cache, cutoff, gaz)[0] if datetime.fromisoformat(i["first_reported"]) >= SINCE]
        ids = archive.update(incidents, now, cutoff, ARCHIVE_DIR)
        n += 1
    current = json.loads(OUTPUT_PATH.read_text())
    if now and current["generated_at"] == now.isoformat(timespec="seconds"):
        for inc in incidents:
            inc["id"] = ids.get(inc["id"], inc["id"])
        current["incidents"] = incidents
        current["stats"]["incidents"] = len(incidents)
        OUTPUT_PATH.write_text(json.dumps(current, ensure_ascii=False, indent=1))
    index = json.loads((ARCHIVE_DIR / "index.json").read_text())
    print(f"{n} runs replayed:", ", ".join(f"{m['month']} {m['incidents']}" for m in index["months"]))


if __name__ == "__main__":
    main()
