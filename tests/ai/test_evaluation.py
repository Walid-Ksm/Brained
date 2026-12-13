import numpy as np
import pytest

from ai.evaluation.metrics import evaluate_region
from ai.evaluation.run import HOLDOUT_PATH, LIMITATION, evaluate, summarize


def test_metrics_in_physical_space():
    shape = (4, 4, 4)
    left, right = np.zeros(shape, dtype=bool), np.zeros(shape, dtype=bool)
    left[1, 1, 1] = True
    right[2, 1, 1] = True
    metrics = evaluate_region(left, right, np.diag([2, 3, 4, 1]))
    assert metrics == {
        "dice": 0, "hd95_mm": 2, "relative_volume_error": 0,
        "prediction_voxels": 1, "reference_voxels": 1,
    }


def test_empty_mask_policy_and_summary_excludes_undefined():
    empty = np.zeros((3, 3, 3), dtype=bool)
    nonempty = ~empty
    both_empty = evaluate_region(empty, empty, np.eye(4))
    missed = evaluate_region(empty, nonempty, np.eye(4))
    assert both_empty["dice"] == 1
    assert both_empty["hd95_mm"] is None
    assert missed["dice"] == 0
    assert missed["relative_volume_error"] == 1
    rows = [{"region": "whole_tumor", **metrics} for metrics in [both_empty, missed]]
    by_metric = {row["metric"]: row for row in summarize(rows) if row["region"] == "whole_tumor"}
    assert by_metric["dice"]["mean"] == 0.5
    assert by_metric["hd95_mm"]["defined"] == 0
    assert by_metric["dice"]["interpretation"] == LIMITATION


def test_only_fixed_holdout_cases_are_accepted(tmp_path):
    ids = HOLDOUT_PATH.read_text().split()
    assert len(ids) == len(set(ids)) == 48
    assert "BRATS_457" not in ids
    with pytest.raises(ValueError, match="holdout"):
        evaluate(tmp_path, tmp_path, ["BRATS_457"])
