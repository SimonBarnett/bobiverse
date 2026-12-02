"""!bored hands out a list that was fetched before the seat spoke."""
import gitclaim


def test_take_ready_job_is_prefetched_and_one_seat(monkeypatch):
    gitclaim._ready_rows.clear()

    def fake():
        return [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "issue_id": "#11635",
                "url": "https://github.com/SimonBarnett/bobiverse/pull/11635",
                "title": "next",
            },
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "issue_id": "11640",
                "url": "https://github.com/SimonBarnett/bobiverse/issues/11640",
                "title": "after",
            },
        ]

    monkeypatch.setattr(gitclaim, "fetch_gitlocal_work", fake)
    assert gitclaim.refresh_ready_work() == 2
    first = gitclaim.take_ready_job("marchhare-cloud1")
    again = gitclaim.take_ready_job("marchhare-cloud1")
    second = gitclaim.take_ready_job("flamingo-cloud1")
    assert first["id"] == "#11635"
    assert again["id"] == "#11635"
    assert second["id"] == "#11640"
    gitclaim.refresh_ready_work()
    assert gitclaim.take_ready_job("marchhare-cloud1")["id"] == "#11635"
    assert gitclaim.take_ready_job("redqueen-cloud1") is None

    # In-memory pin survives another refresh before the second seat speaks.
    assert gitclaim.refresh_ready_work() == 2
    assert gitclaim.take_ready_job("flamingo-cloud1")["id"] == "#11640"
