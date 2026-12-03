from recentdisaster.victims import combine


def test_one_report_misfiling_a_count_as_deaths_is_dropped():
    # "91 Korban Kebakaran Pool Damri": 91 dead in one report, 91 displaced in several.
    reports = [{"dead": 91}, {"displaced": 91}, {"displaced": 90}, {"displaced": 91, "houses": 13}, {}]
    assert combine(reports, "kebakaran") == {"displaced": 91, "houses": 13}


def test_a_big_incident_needs_several_reports_behind_a_field():
    reports = [{"dead": 2}] + [{"displaced": 90}] * 10 + [{}] * 30
    assert combine(reports, "kebakaran") == {"displaced": 90}
    assert combine([{"dead": 2}, {}, {}], "kebakaran") == {"dead": 2}


def test_a_rising_toll_is_kept_and_a_lone_outlier_is_not():
    assert combine([{"dead": 13}, {"dead": 13}, {"dead": 27}], "longsor") == {"dead": 27}
    assert combine([{"displaced": 109}, {"displaced": 109}, {"displaced": 5940}], "banjir") == {"displaced": 109}
    # A total several reports agree on stands, however far above the early counts.
    assert combine([{"injured": 25}] * 5 + [{"injured": 432}, {"injured": 426}], "mbg") == {"injured": 432}


def test_counts_impossible_for_the_category_are_dropped():
    assert combine([{"affected": 84699}, {"affected": 32}, {"affected": 10}], "kecelakaan") == {"affected": 32}
    assert combine([{"displaced": 2650, "dead": 2}], "kecelakaan") == {"dead": 2}
    assert combine([{"displaced": 2650}], "banjir") == {"displaced": 2650}
