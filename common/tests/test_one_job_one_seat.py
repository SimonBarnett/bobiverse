"""A live offer stays with one seat."""
import gitclaim


def test_pin_holds_without_a_timestamp():
    assert gitclaim.offer_pin_holds({"offered_to": "marchhare-cloud1"}, 1_000.0)


def test_pin_holds_inside_the_window_and_releases_after():
    row = {"offered_to": "flamingo-cloud2", "offered_ts": "2026-12-01T21:00:00+00:00"}
    now = gitclaim.datetime.fromisoformat("2026-12-01T21:00:30+00:00").timestamp()
    assert gitclaim.offer_pin_holds(row, now)
    later = now + gitclaim.OFFER_TIMEOUT_S + 5
    assert not gitclaim.offer_pin_holds(row, later)


def test_empty_pin_does_not_hold():
    assert not gitclaim.offer_pin_holds({}, 1.0)


def test_sticky_max_offer_still_blocks_a_second_job(tmp_path):
    doc = {
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "id": "11364",
                "offered_to": "marchhare-cloud1",
                "offered_count": gitclaim.OFFER_STICKY_MAX,
            }
        ],
        "accepted": [],
    }
    open_job = gitclaim._seat_open_job_in(tmp_path, doc, "marchhare-cloud1", 1_000.0, set())
    assert open_job.startswith("offered MRB")
