"""#bobiverse hears CI completion, not every git webhook line."""
import bobreport


def test_ci_complete_and_failure_lines():
    ok = bobreport.format_ci_fleet_line(
        {
            "action": "completed",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "workflow_run": {
                "name": "build-jeeves",
                "status": "completed",
                "conclusion": "success",
                "head_sha": "abcdef1234567890",
                "html_url": "https://github.com/SimonBarnett/bobiverse/actions/runs/1",
            },
        }
    )
    assert ok.startswith("CI complete SimonBarnett/bobiverse build-jeeves success abcdef123456")
    bad = bobreport.format_ci_fleet_line(
        {
            "action": "completed",
            "workflow_run": {"name": "build-jeeves", "conclusion": "failure", "status": "completed"},
        }
    )
    assert bad.startswith("CI failure build-jeeves failure")
    assert bobreport.format_ci_fleet_line({"action": "requested", "workflow_run": {"status": "queued"}}) == ""


def test_pull_request_is_not_a_ci_line():
    assert bobreport.format_ci_fleet_line({"action": "opened", "pull_request": {"number": 1}}) == ""
