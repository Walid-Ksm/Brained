package org.brained;

import java.time.Duration;
import java.time.LocalDate;
import java.util.List;
import org.brained.common.Api;
import org.brained.common.PlatformClient;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;

@RestController
class Evolution {
    private final JdbcClient db;
    private final PlatformClient patients;

    Evolution(JdbcClient db, @Value("${PATIENT_URL:http://patient:8080}") String url) {
        this.db = db;
        patients = new PlatformClient(url, Duration.ofSeconds(10));
    }

    @GetMapping("/api/v1/patients/{id}/evolution")
    Series evolution(@AuthenticationPrincipal Jwt user, @PathVariable String id) {
        Api.require(Api.doctor(user) || Api.patient(user));
        patients.get("/api/v1/patients/{id}", user, id);
        var measurements = db.sql("""
            select exam_date, volume_cm3, model_version
            from (select distinct on(exam_ref) exam_date, volume_cm3, model_version
                  from measurement where patient_ref=:patient order by exam_ref, recorded_at desc) as latest
            order by exam_date
            """).param("patient", id).query((rs, row) -> new Measurement(
                rs.getObject(1, LocalDate.class), rs.getDouble(2), rs.getString(3))).list();
        return new Series(measurements, measurements.stream().map(Measurement::segmentationModelVersion).distinct().count() > 1);
    }

    @PostMapping("/internal/measurements")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    void record(@AuthenticationPrincipal Jwt caller, @RequestBody Write item) {
        Api.require(Api.worker(caller));
        db.sql("""
            insert into measurement(analysis_ref,patient_ref,exam_ref,exam_date,volume_cm3,model_version)
            values(:a,:p,:e,:d,:v,:m) on conflict(analysis_ref) do update
            set volume_cm3=excluded.volume_cm3, model_version=excluded.model_version
            """).param("a", item.analysisId).param("p", item.patientRef).param("e", item.examRef)
            .param("d", item.date).param("v", item.volumeCm3).param("m", item.segmentationModelVersion).update();
    }

    record Measurement(LocalDate date, double volumeCm3, String segmentationModelVersion) {}
    record Series(List<Measurement> measurements, boolean mixedModelVersions) {}
    record Write(String analysisId, String patientRef, String examRef, LocalDate date, double volumeCm3,
                 String segmentationModelVersion) {}
}
