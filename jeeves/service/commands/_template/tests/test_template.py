from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
WF = HERE / "build-workflow.yml"
YML = HERE / "build.yml"


def test_pattern_scopes_one_command():
    workflow = WF.read_text(encoding="utf-8")
    build = YML.read_text(encoding="utf-8")
    assert "jeeves/service/commands/command-name/tests" in workflow
    assert "jeeves/service/tests" not in workflow.split("pytest")[-1]
    assert "another command" not in workflow
    assert "do not run jeeves/service/tests" in build
