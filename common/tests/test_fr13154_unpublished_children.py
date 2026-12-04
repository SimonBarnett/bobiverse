"""FR #13154: unpublished children build first; the parent stays held."""
from __future__ import annotations

import build_progress


def test_fr13154_only_the_child_ahead_of_main_dispatches():
    children = ["1.1.1", "1.1.2"]
    ahead = {"1.1.1": 0, "1.1.2": 2}
    assert build_progress.children_ahead(children, ahead) == ["1.1.2"]
    waiting = ["1.1.2"]
    running = [{"code": "1.1.2", "conclusion": "", "status": "in_progress"}]
    assert build_progress.parent_held(waiting, running) is True
    done = [{"code": "1.1.2", "conclusion": "success", "status": "completed"}]
    assert build_progress.parent_held(waiting, done) is False
