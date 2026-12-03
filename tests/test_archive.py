import json
from datetime import datetime, timedelta

import pytest

from recentdisaster import archive
from recentdisaster.cluster import PAST_DAYS, event_age_days, past_fields
from recentdisaster.config import WIB

NOW = datetime(2026, 10, 20, 14, 0, tzinfo=WIB)


def inc(id_, *sources, title="Banjir di Garut", **kw):
    """sources: (url, hours before NOW[, victims])."""
    src = [{"name": "S", "url": u, "title": title, "published": (NOW - timedelta(hours=h)).isoformat(),
            **({"victims": v[0]} if v else {})} for u, h, *v in sources]
    src.sort(key=lambda s: s["published"])
    return {"id": id_, "category": "banjir", "title": title, "victims": kw.pop("victims", {}), "affected_entities": [],
            "event_time": None, "first_reported": src[0]["published"], "last_reported": src[-1]["published"],
            "sources": src, "report_count": len(src), "confidence": 0.9, **kw}


def entries(root):
    return [e for p in sorted(root.glob("????-??.json")) for e in json.loads(p.read_text())["incidents"]]


def run(root, incidents, now=NOW):
    return archive.update(incidents, now, now - timedelta(hours=24), root)


def test_follow_up_runs_extend_one_entry_and_keep_its_id(tmp_path):
    run(tmp_path, [inc("a1", ("https://x.id/1", 20), ("https://x.id/2", 6))])
    later = NOW + timedelta(hours=12)
    # Next run: report 1 is out of the window; 2 and a new 3 cluster under another id.
    ids = archive.update([inc("b2", ("https://x.id/2", 6, {"dead": 2}), ("https://x.id/3", -10))],
                         later, later - timedelta(hours=24), tmp_path)
    assert ids == {"b2": "a1"}
    later2 = later + timedelta(hours=12)
    archive.update([inc("c3", ("https://x.id/3", -10), ("https://x.id/4", -20))], later2, later2 - timedelta(hours=24), tmp_path)
    [e] = entries(tmp_path)
    assert e["id"] == "a1"
    assert e["report_count"] == 4 and len(e["refs"]) == 4
    assert e["victims"] == {"dead": 2}  # report 2's count, kept after it left the window
    assert e["ref_victims"] == {archive._ref("https://x.id/2"): {"dead": 2}}
    assert "confidence" not in e and "title" not in e["sources"][0] and "victims" not in e["sources"][1]


def test_a_misread_count_leaves_with_its_report(tmp_path):
    # Report 1 misread "91 korban" as 91 dead; the run that re-extracts it inside the window drops it.
    run(tmp_path, [inc("a1", ("https://x.id/1", 20, {"dead": 91}), ("https://x.id/2", 30, {"displaced": 91}))])
    assert entries(tmp_path)[0]["victims"] == {"dead": 91, "displaced": 91}
    run(tmp_path, [inc("a1", ("https://x.id/1", 20, {"displaced": 91}))])
    [e] = entries(tmp_path)
    assert e["victims"] == {"displaced": 91}


def test_reports_dropped_inside_the_window_leave_the_archive(tmp_path):
    run(tmp_path, [inc("a1", ("https://x.id/1", 3)), inc("z9", ("https://x.id/9", 30), ("https://x.id/8", 2))])
    # Re-extraction: report 1 is no incident after all, report 8 left its cluster.
    run(tmp_path, [])
    [e] = entries(tmp_path)
    assert e["id"] == "z9" and e["report_count"] == 1


def test_split_cluster_becomes_two_entries(tmp_path):
    run(tmp_path, [inc("a1", ("https://x.id/1", 30), ("https://x.id/2", 5), ("https://x.id/3", 4))])
    ids = run(tmp_path, [inc("p", ("https://x.id/2", 5)), inc("q", ("https://x.id/3", 4))])
    assert ids["p"] == "a1" and ids["q"] == "q"
    assert sorted(e["report_count"] for e in entries(tmp_path)) == [1, 2]


def test_unrelated_incident_with_the_same_id_is_renamed(tmp_path):
    run(tmp_path, [inc("a1", ("https://x.id/1", 30))])
    ids = run(tmp_path, [inc("a1", ("https://x.id/5", 1))])
    assert ids["a1"] != "a1"
    assert len({e["id"] for e in entries(tmp_path)}) == 2


def test_months_and_index(tmp_path):
    # 31 Oct 23:00 WIB is October; 1 Nov 06:00 WIB (30 Oct 23:00 UTC + 31h) is November.
    now = datetime(2026, 11, 1, 8, 0, tzinfo=WIB)
    a = inc("a", ("https://x.id/a", 0))
    a["sources"][0]["published"] = a["first_reported"] = "2026-10-31T16:00:00+00:00"
    b = inc("b", ("https://x.id/b", 0))
    b["sources"][0]["published"] = b["first_reported"] = "2026-10-31T23:00:00+00:00"
    run(tmp_path, [a, b], now=now)
    assert [e["id"] for e in json.loads((tmp_path / "2026-10.json").read_text())["incidents"]] == ["a"]
    assert [e["id"] for e in json.loads((tmp_path / "2026-11.json").read_text())["incidents"]] == ["b"]
    index = json.loads((tmp_path / "index.json").read_text())
    assert [(m["month"], m["incidents"]) for m in index["months"]] == [("2026-10", 1), ("2026-11", 1)]


def test_google_news_links_are_capped_but_counted(tmp_path):
    srcs = [(f"https://news.google.com/rss/articles/{n}", 10 - n * 0.5) for n in range(12)] + [("https://detik.com/x", 1)]
    run(tmp_path, [inc("a", *srcs)])
    [e] = entries(tmp_path)
    assert e["report_count"] == 13
    assert len(e["sources"]) == archive.MAX_SOURCES
    assert any("detik.com" in s["url"] for s in e["sources"])


@pytest.mark.parametrize("event_time, age", [
    ("2026-10-18", 2),
    ("2026-10-03T22:00:00+07:00", 17),
    ("2025-07", 476),           # month only: counted from the 1st
    ("2024-??-??", None),       # unreadable
    ("2026-11-22T13:00:00+07:00", None),  # future: a misread date
    (None, None),
])
def test_event_age(event_time, age):
    assert event_age_days(event_time, "2026-10-20T09:00:00+07:00") == age


def test_past_flag_threshold():
    reported = datetime(2026, 10, 20, 9, 0, tzinfo=WIB)
    assert past_fields((reported - timedelta(days=PAST_DAYS)).date().isoformat(), reported)["past"]
    assert not past_fields((reported - timedelta(days=PAST_DAYS - 1)).date().isoformat(), reported)["past"]


def mine(id_, *sources, title, **kw):
    return inc(id_, *sources, title=title, category=kw.pop("category", "longsor"), kab_kota="Kabupaten Bogor", **kw)


def two_days_on(root, *incidents):
    later = NOW + timedelta(days=2)
    return archive.update(list(incidents), later, later - timedelta(hours=24), root)


def test_a_follow_up_sharing_no_source_joins_the_incident_it_follows(tmp_path):
    run(tmp_path, [mine("a1", ("https://x.id/1", 5, {"dead": 13}), title="Longsor Tambang Emas Pongkor, 13 Tewas")])
    ids = two_days_on(tmp_path, mine("b2", ("https://x.id/2", -40, {"dead": 27}), category="lainnya",
                                     title="Daftar 27 Korban Tambang Emas Pongkor"))
    assert ids == {"b2": "a1"}
    [e] = entries(tmp_path)
    assert e["report_count"] == 2 and e["victims"] == {"dead": 27}


@pytest.mark.parametrize("follow", [
    mine("b2", ("https://x.id/2", -40), title="Banjir Rendam Perumahan di Cibinong"),  # no shared words
    mine("b2", ("https://x.id/2", -40), title="Tambang Emas Pongkor Longsor Lagi", kecamatan="Cigudeg"),
    mine("b2", ("https://x.id/2", -40), title="Kebakaran Tambang Emas Pongkor", category="kebakaran"),
])
def test_unrelated_incidents_are_not_follow_ups(tmp_path, follow):
    run(tmp_path, [mine("a1", ("https://x.id/1", 5), title="Longsor Tambang Emas Pongkor", kecamatan="Nanggung")])
    assert two_days_on(tmp_path, follow) == {"b2": "b2"}


def test_a_follow_up_comes_within_days(tmp_path):
    run(tmp_path, [mine("a1", ("https://x.id/1", 5), title="Longsor Tambang Emas Pongkor")])
    later = NOW + timedelta(days=6)
    ids = archive.update([mine("b2", ("https://x.id/2", -140), title="Longsor Tambang Emas Pongkor")],
                         later, later - timedelta(hours=24), tmp_path)
    assert ids == {"b2": "b2"}


def test_incidents_the_run_kept_apart_stay_apart(tmp_path):
    # Both in this run's window: clustering already judged them, the archive does not merge them.
    run(tmp_path, [mine("a1", ("https://x.id/1", 5), title="Longsor Tambang Emas Pongkor"),
                   mine("b2", ("https://x.id/2", 2), title="Longsor Tambang Emas Pongkor Lagi")])
    assert len(entries(tmp_path)) == 2


def test_one_stray_report_does_not_chain_two_events(tmp_path):
    cirebon = inc("c1", ("https://x.id/c1", 30), ("https://x.id/c2", 20), title="Keracunan MBG Kalijaga",
                  category="mbg", kab_kota="Kota Cirebon")
    run(tmp_path, [cirebon])
    # This run's Bogor cluster wrongly picked up report c2 from the Cirebon event.
    ids = run(tmp_path, [inc("b1", ("https://x.id/c2", 20), ("https://x.id/b2", 5), ("https://x.id/b3", 4),
                             title="Keracunan MBG Dramaga", category="mbg", kab_kota="Kabupaten Bogor")])
    assert ids == {"b1": "b1"}
    by_id = {e["id"]: e for e in entries(tmp_path)}
    assert by_id["c1"]["report_count"] == 1  # c2 moved with the run's cluster
    assert by_id["b1"]["report_count"] == 3


@pytest.mark.parametrize("kw, joins", [
    ({"kab_kota": "Kabupaten Garut", "kecamatan": "Banjarwangi"}, True),
    ({"kab_kota": "Kabupaten Garut", "kecamatan": "Pameungpeuk"}, False),  # another landslide
    ({"kab_kota": None}, True),  # place unknown: no conflict
])
def test_a_report_shared_with_an_entry_joins_it_unless_they_conflict(tmp_path, kw, joins):
    run(tmp_path, [inc("a1", ("https://x.id/1", 30), ("https://x.id/2", 20), title="Longsor Banjarwangi",
                       category="longsor", kab_kota="Kabupaten Garut", kecamatan="Banjarwangi")])
    ids = run(tmp_path, [inc("b1", ("https://x.id/2", 20), ("https://x.id/3", 5), title="Longsor", category="longsor", **kw)])
    assert (ids["b1"] == "a1") is joins


def test_many_shared_reports_join_despite_a_conflicting_place(tmp_path):
    # One fire, two kecamatan from two extractions; five shared reports settle it.
    old = [(f"https://x.id/{n}", 22 - n) for n in range(6)]
    run(tmp_path, [inc("a1", *old, title="Kebakaran Pool DAMRI", category="kebakaran", kab_kota="Kota Bandung", kecamatan="Cicendo")])
    ids = run(tmp_path, [inc("b1", *old[2:], ("https://x.id/9", 1), title="Kebakaran Pool DAMRI", category="kebakaran",
                             kab_kota="Kota Bandung", kecamatan="Cidadap")])
    assert ids == {"b1": "a1"}


def test_the_dashboard_loads_a_page_file_and_one_source_shard(tmp_path):
    run(tmp_path, [inc("a1", ("https://x.id/1", 5, {"dead": 2})), inc("b2", ("https://x.id/2", 3))])
    [month] = json.loads((tmp_path / "index.json").read_text())["months"]
    page = json.loads((tmp_path / "page" / f"{month['month']}.json").read_text())["incidents"]
    assert {e["id"] for e in page} == {"a1", "b2"}
    assert not {"refs", "ref_victims", "sources"} & {k for e in page for k in e}
    assert page[0]["victims"] or page[1]["victims"]
    shard = json.loads((tmp_path / "sources" / month["month"] / "a.json").read_text())
    assert shard["a1"][0]["url"] == "https://x.id/1"
    # The version follows the archive file: a change elsewhere in the month gives a new one.
    run(tmp_path, [inc("a1", ("https://x.id/1", 5, {"dead": 3})), inc("b2", ("https://x.id/2", 3))])
    assert json.loads((tmp_path / "index.json").read_text())["months"][0]["v"] != month["v"]
