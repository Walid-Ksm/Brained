import numpy as np
import pytest

from ai.evaluation.compare_bundle import lowest_whole_tumor_cases, official_labels


def test_official_labels_map_to_msd_ids():
    np.testing.assert_array_equal(official_labels(np.array([0, 1, 2, 4])), [0, 2, 1, 3])
    with pytest.raises(ValueError, match="unexpected labels"):
        official_labels(np.array([3]))


def test_worst_cases_use_whole_tumor_and_break_ties_by_id(tmp_path):
    scores = tmp_path / "scores.csv"
    scores.write_text(
        "case_id,region,dice\nB,whole_tumor,0.1\nA,whole_tumor,0.1\nC,whole_tumor,0.2\n"
        "D,whole_tumor,0.3\nD,tumor_core,0.0\n"
    )
    assert lowest_whole_tumor_cases(scores) == ["A", "B", "C"]
