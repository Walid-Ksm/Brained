from io import BytesIO
import json
from zipfile import ZipFile

import pytest

from ai.evaluation.lumiere import MODEL, REGIONS, measurements


def fixture(value):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for visit, volume in (("week-000-1", 1000), ("week-000-2", 5000), ("week-010", value)):
            path = (f"Imaging/Patient-001/{visit}/DeepBraTumIA-segmentation/"
                    "atlas/segmentation/measured_volumes_in_mm3.json")
            archive.writestr(path, json.dumps({name: volume for name in REGIONS}))
    return ZipFile(buffer)


def test_repeated_visits_use_one_week_point_and_convert_mm3_to_cm3():
    with fixture(2000) as archive:
        result = measurements(archive, "Patient-001", 2)
        assert [item["volume_cm3"] for item in result] == [3, 6]
        assert [item["date"] for item in result] == ["2000-01-01", "2000-03-11"]
        assert all(item["segmentation_model_version"] == MODEL for item in result)
        assert result == measurements(archive, "Patient-001", 2)


def test_invalid_release_volume_is_rejected():
    with fixture(-10) as archive, pytest.raises(ValueError, match="Unexpected automated region volumes"):
        measurements(archive, "Patient-001", 2)
