package org.brained;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.time.*;
import java.util.*;
import org.brained.common.Api;
import org.brained.common.PlatformClient;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/analyses")
class Reports {
    private final AnalysisJobs jobs;
    private final JdbcClient database;
    private final ObjectMapper json;
    private final PlatformClient patients;
    private final PlatformClient dashboard;

    Reports(AnalysisJobs jobs, JdbcClient database, ObjectMapper json,
            @Value("${PATIENT_URL:http://patient:8080}") String patients,
            @Value("${DASHBOARD_URL:http://dashboard:8080}") String dashboard) {
        this.jobs = jobs;
        this.database = database;
        this.json = json;
        this.patients = new PlatformClient(patients, Duration.ofSeconds(10));
        this.dashboard = new PlatformClient(dashboard, Duration.ofSeconds(10));
    }

    record Measurement(LocalDate date, double volumeCm3, String segmentationModelVersion) {}

    record Content(String examRef, LocalDate examDate, String reviewStatus, double volumeCm3,
                   double maxDiameterMm, Map<?, ?> regionVolumesCm3, List<?> distancesMm,
                   Map<?, ?> modelInfo, List<Measurement> previousMeasurements, boolean mixedModelVersions) {}

    record Report(String id, String analysisId, String status, Content deterministicContent,
                  String narrative, List<?> sources) {}

    @GetMapping("/reports")
    List<Report> publishedReports(@AuthenticationPrincipal Jwt caller, @RequestParam("patient_ref") String patient) {
        checkPatient(caller, patient);
        return database.sql("""
            select p.analysis_id, p.deterministic_content
            from published_report p join analysis a on a.id=p.analysis_id
            where a.patient_ref=:patient
            order by a.exam_date desc, p.published_at desc
            """).param("patient", patient).query((row, index) ->
                report(row.getString("analysis_id"), "PUBLISHED", decode(row.getString("deterministic_content"))))
            .list();
    }

    @GetMapping("/{id}/report")
    Report get(@AuthenticationPrincipal Jwt caller, @PathVariable String id) {
        Api.require(Api.doctor(caller) || Api.patient(caller));
        var analysis = jobs.get(id);
        checkPatient(caller, analysis.patient());
        return published(id).orElseGet(() -> {
            if (!Api.doctor(caller) || !"COMPLETED".equals(analysis.view().processingStatus())) throw Api.missing();
            return report(id, "DRAFT", draft(caller, analysis));
        });
    }

    @PostMapping("/{id}/report")
    @Transactional
    public Report publish(@AuthenticationPrincipal Jwt caller, @PathVariable String id,
                          @RequestHeader(value = "X-Correlation-ID", required = false) String correlation) {
        Api.require(Api.doctor(caller));
        var analysis = jobs.get(id);
        checkPatient(caller, analysis.patient());
        if (!"COMPLETED".equals(analysis.view().processingStatus())
                || !"APPROVED".equals(analysis.view().reviewStatus())) {
            throw AnalysisJobs.invalid("Approve the completed analysis before publishing its report.");
        }
        var existing = published(id);
        if (existing.isPresent()) return existing.get();

        int inserted = database.sql("""
            insert into published_report(analysis_id,deterministic_content)
            values(:id,cast(:content as jsonb)) on conflict(analysis_id) do nothing
            """).param("id", id).param("content", jobs.encode(draft(caller, analysis))).update();
        if (inserted == 1) {
            jobs.audit(caller.getSubject(), "REPORT_PUBLISHED", id, "SUCCESS",
                correlation == null ? Api.id() : correlation);
        }
        return published(id).orElseThrow();
    }

    private void checkPatient(Jwt caller, String patient) {
        Api.require(Api.doctor(caller) || Api.patient(caller));
        patients.get("/api/v1/patients/{id}", caller, patient);
    }

    private Optional<Report> published(String id) {
        return database.sql("select deterministic_content from published_report where analysis_id=:id")
            .param("id", id).query(String.class).optional()
            .map(content -> report(id, "PUBLISHED", decode(content)));
    }

    private Content draft(Jwt caller, AnalysisJobs.Row analysis) {
        Map<?, ?> series = dashboard.get("/api/v1/patients/{id}/evolution", caller, analysis.patient());
        var measurements = ((List<?>) series.get("measurements")).stream()
            .map(value -> json.convertValue(value, Measurement.class)).toList();
        return content(analysis, measurements);
    }

    static Content content(AnalysisJobs.Row analysis, List<Measurement> measurements) {
        var view = analysis.view();
        var result = view.result();
        var earlier = measurements.stream().filter(item -> item.date().isBefore(analysis.date()))
            .sorted(Comparator.comparing(Measurement::date)).toList();
        boolean mixed = earlier.stream().anyMatch(item ->
            !Objects.equals(view.segmentationModelVersion(), item.segmentationModelVersion()));
        return new Content(view.examRef(), analysis.date(), view.reviewStatus(),
            ((Number) result.get("volume_cm3")).doubleValue(),
            ((Number) result.get("max_diameter_mm")).doubleValue(),
            (Map<?, ?>) result.get("region_volumes_cm3"), (List<?>) result.get("distances_mm"),
            (Map<?, ?>) result.get("model_info"), earlier, mixed);
    }

    private Content decode(String content) {
        try {
            return json.readValue(content, Content.class);
        } catch (JsonProcessingException exception) {
            throw new IllegalStateException("Invalid published report", exception);
        }
    }

    private static Report report(String analysis, String status, Content content) {
        String reportId = UUID.nameUUIDFromBytes(("report:" + analysis).getBytes(StandardCharsets.UTF_8)).toString();
        return new Report(reportId, analysis, status, content, null, List.of());
    }
}
