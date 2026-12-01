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
