"""MRB #10896: pin that merged hot-assign lesson hostile lives on job-mrb (#10897), not this harvest pin."""
from __future__ import annotations

from repo_layout import REPO

JOB_MRB_TEST = REPO / "common" / "tests" / "test_mrb10894_hostile_hot_assign_merged.py"
THIS_TEST = REPO / "common" / "tests" / "test_mrb10894_hostile_hot_assign_merged_done.py"


def test_mrb10896_job_mrb_merged_lesson_test_present_on_main():
    assert JOB_MRB_TEST.is_file()
    text = JOB_MRB_TEST.read_text(encoding="utf-8")
    assert "test_mrb10894_hot_assign_merged_lesson_contiguous_in_job_mrb" in text
    assert "test_mrb10894_not_in_harvest_skill" in text


def test_mrb10896_harvest_pin_excludes_moved_intake_anchor():
    body = THIS_TEST.read_text(encoding="utf-8")
    assert "in_377d947b4dcb4637" in body
    assert "not in text" in body or "not in h" in body