package org.brained;

import static org.junit.jupiter.api.Assertions.*;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class ReportContentTest {
    @Test
    void includesOnlyEarlierMeasurementsAndComparesEachVersionToTheCurrentModel() {
        var date = LocalDate.of(2025, 2, 1);
        var result = Map.of("volume_cm3", 2.5, "max_diameter_mm", 11.0,
            "region_volumes_cm3", Map.of("whole_tumor", 2.5), "distances_mm", List.of(),
            "model_info", Map.of("segmentation_version", "v2", "classification_version", "1.0.0"));
        var view = new AnalysisJobs.View("analysis", "exam", "COMPLETED", "APPROVED",
            null, null, null, null, 1, "v2", "preprocessing", result);
        var analysis = new AnalysisJobs.Row(view, "patient", date, "doctor", List.of(), "correlation");
        var sameModel = new Reports.Measurement(date.minusDays(1), 1.2, "v2");
        var otherModel = new Reports.Measurement(date.minusDays(2), 1.4, "v1");
        var current = new Reports.Measurement(date, 2.5, "v2");
        var later = new Reports.Measurement(date.plusDays(1), 7.0, "v3");

        var content = Reports.content(analysis, List.of(sameModel, current, later, otherModel));
        assertEquals(List.of(otherModel, sameModel), content.previousMeasurements());
        assertEquals("APPROVED", content.reviewStatus());
        assertEquals(2.5, content.volumeCm3());
        assertEquals("v2", content.modelInfo().get("segmentation_version"));
        assertTrue(content.mixedModelVersions());
        assertFalse(Reports.content(analysis, List.of(sameModel, current, later)).mixedModelVersions());
    }
}
