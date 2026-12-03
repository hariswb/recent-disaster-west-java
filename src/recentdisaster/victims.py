"""An incident's victim counts from the counts its reports give.

The highest count any report gives is not the count: one misread ("91 korban" read as
91 dead in a fire where 91 residents were displaced) would win and stay. So a count is
dropped when it is impossible for the category, when more reports give that number for
another field, or when it is far above what the other reports say and no other report
backs it. A big incident also needs a few reports behind a field.
"""

import math
from statistics import median

from recentdisaster.models import Victims

# A field needs a count from at least one report in SUPPORT (1 of 1-25, 2 of 26-50...):
# in a 200-report fire, the one report giving deaths misread something.
SUPPORT = 25
# Counts rise as an event is covered (13 dead, then 27), but a lone count far above the
# rest is a misread or a stale first estimate (261 displaced in one report, 90 in thirty).
SPREAD = 2.5
# "91 korban" is read as dead in one report and displaced in ten.
_MISFILED = {"dead", "missing"}

_SOCIAL = {"dead": 20, "missing": 20, "displaced": 0, "houses": 0}
# Above these an extraction is a misread: a regency's population "affected" by one crash.
LIMITS = {
    None: {"dead": 1000, "injured": 5000, "missing": 1000, "displaced": 50000, "affected": 200000, "houses": 20000},
    "kecelakaan": {"dead": 100, "injured": 300, "missing": 50, "displaced": 0, "affected": 300, "houses": 20},
    "kebakaran": {"dead": 100, "displaced": 3000, "affected": 5000, "houses": 1000},
    "perundungan": _SOCIAL,
    "kekerasan_seksual": _SOCIAL,
    "kekerasan_anak": _SOCIAL,
    "tppo": {**_SOCIAL, "missing": 200},
    "tawuran": _SOCIAL,
}


def plausible(field: str, n: int, category: str | None) -> bool:
    return n <= LIMITS.get(category, {}).get(field, LIMITS[None][field])


def _backed(n: int, vals: list[int]) -> bool:
    """Another report gives about the same count."""
    return sum(abs(n - m) <= 0.1 * n for m in vals) >= 2


def combine(reports: list[dict], category: str | None) -> dict[str, int]:
    """`reports`: each report's victims (empty for a report that gives none)."""
    given = {
        field: [n for v in reports if (n := v.get(field)) and plausible(field, n, category)]
        for field in Victims.model_fields
    }
    need = math.ceil(len(reports) / SUPPORT)
    out = {}
    for field, vals in given.items():
        if field in _MISFILED:
            vals = [n for n in vals if n < 10 or all(
                vals.count(n) >= other.count(n) for f, other in given.items() if f != field)]
        if vals and len(vals) >= need:
            mid = median(vals)
            out[field] = max(n for n in vals if n <= SPREAD * mid or _backed(n, vals))
    return out
