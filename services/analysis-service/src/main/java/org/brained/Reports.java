package org.brained;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.sql.ResultSet;
import java.sql.SQLException;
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
    private final PlatformClient imaging;
    private final PlatformClient rag;
    private final AnalysisWorker worker;

    Reports(AnalysisJobs jobs, JdbcClient database, ObjectMapper json, AnalysisWorker worker,
            @Value("${PATIENT_URL:http://patient:8080}") String patients,
            @Value("${DASHBOARD_URL:http://dashboard:8080}") String dashboard,
            @Value("${IMAGING_URL:http://imaging:8080}") String imaging,
            @Value("${RAG_URL:}") String rag) {
        this.jobs = jobs;
        this.database = database;
        this.json = json;
        this.patients = new PlatformClient(patients, Duration.ofSeconds(10));
        this.dashboard = new PlatformClient(dashboard, Duration.ofSeconds(10));
        this.imaging = new PlatformClient(imaging, Duration.ofSeconds(10));
        this.rag = rag.isBlank() ? null : new PlatformClient(rag, Duration.ofSeconds(40));
        this.worker = worker;
    }

    record Measurement(LocalDate date, double volumeCm3, String segmentationModelVersion) {}

    record Content(String examRef, LocalDate examDate, String reviewStatus, double volumeCm3,
                   double maxDiameterMm, Map<?, ?> regionVolumesCm3, List<?> distancesMm,
                   Map<?, ?> modelInfo, List<Measurement> previousMeasurements, boolean mixedModelVersions) {}

    record Report(String id, String analysisId, String status, Content deterministicContent,
                  String narrative, List<?> sources,
                  @JsonInclude(JsonInclude.Include.NON_NULL) String narrativeRevision) {}
    record Narrative(String narrative, List<?> sources) {}
    record Candidate(String revision, Narrative content) {}
    record Publish(String narrativeRevision) {}
    enum Topic { VOLUME, LONGITUDINAL }
    record NarrativeRequest(Topic topic) {}

    @GetMapping("/reports")
    List<Report> publishedReports(@AuthenticationPrincipal Jwt caller, @RequestParam("patient_ref") String patient) {
        checkPatient(caller, patient);
        return database.sql("""
            select p.analysis_id, p.deterministic_content, p.narrative, p.narrative_sources
            from published_report p join analysis a on a.id=p.analysis_id
            where a.patient_ref=:patient
            order by a.exam_date desc, p.published_at desc
            """).param("patient", patient).query((row, index) -> publishedReport(row))
            .list();
    }

    @GetMapping("/{id}/report")
    Report get(@AuthenticationPrincipal Jwt caller, @PathVariable String id) {
        Api.require(Api.doctor(caller) || Api.patient(caller));
        var analysis = jobs.get(id);
        checkPatient(caller, analysis.patient());
        return published(id).orElseGet(() -> {
            if (!Api.doctor(caller) || !"COMPLETED".equals(analysis.view().processingStatus())) throw Api.missing();
            return report(id, "DRAFT", draft(caller, analysis), candidate(id).orElse(null));
        });
    }

    @PostMapping("/{id}/report/narrative")
    Report generate(@AuthenticationPrincipal Jwt caller, @PathVariable String id,
                    @RequestBody(required = false) NarrativeRequest request) {
        Api.require(Api.doctor(caller));
        var analysis = jobs.get(id);
        checkPatient(caller, analysis.patient());
        if (!"COMPLETED".equals(analysis.view().processingStatus()) || published(id).isPresent())
            throw AnalysisJobs.invalid("Narratives can be generated only for completed, unpublished reports.");
        Narrative reply = explain(caller, analysis.patient(), request);
        Candidate proposed = reply.narrative == null ? null : new Candidate(Api.id(), reply);
        if (proposed != null) {
            database.sql("""
                insert into report_narrative_draft(analysis_id,revision,narrative,sources)
                values(:id,:revision,:narrative,cast(:sources as jsonb))
                on conflict(analysis_id) do update
                set revision=excluded.revision,narrative=excluded.narrative,sources=excluded.sources
                """).param("id", id).param("revision", proposed.revision)
                .param("narrative", proposed.content.narrative).param("sources", jobs.encode(proposed.content.sources))
                .update();
        }
        return report(id, "DRAFT", draft(caller, analysis), proposed);
    }

    @PostMapping("/reports/narrative-preview")
    Narrative preview(@AuthenticationPrincipal Jwt caller, @RequestParam("patient_ref") String patient,
                      @RequestBody(required = false) NarrativeRequest request) {
        Api.require(Api.doctor(caller));
        checkPatient(caller, patient);
        return explain(caller, patient, request);
    }

    private Narrative explain(Jwt caller, String patient, NarrativeRequest request) {
        Topic topic = request == null || request.topic == null ? Topic.LONGITUDINAL : request.topic;
        String question = topic == Topic.VOLUME ? "Comment compter les voxels du volume de segmentation ?"
            : "Quelles sont les limites des mesures de volume pour le suivi de la réponse radiologique ?";
        if (rag != null) {
            try {
                List<?> exams = imaging.client().get().uri("/api/v1/exams?patient_ref={patient}", patient)
                    .headers(headers -> headers.setBearerAuth(caller.getTokenValue())).retrieve().body(List.class);
                var reply = rag.client().post().uri("/api/v1/narratives")
                    .headers(headers -> headers.setBearerAuth(worker.token()))
                    .body(Map.of("question", question,
                        "exam_count", exams == null ? 0 : exams.size()))
                    .retrieve().body(Narrative.class);
                if (reply != null && reply.narrative != null && reply.sources != null)
                    return reply;
            } catch (RuntimeException error) {
                org.slf4j.LoggerFactory.getLogger(Reports.class).warn("Narrative generation unavailable for patient {}", patient);
            }
        }
        return new Narrative(null, List.of());
    }

    @PostMapping("/{id}/report")
    @Transactional
    public Report publish(@AuthenticationPrincipal Jwt caller, @PathVariable String id,
                          @RequestBody(required = false) Publish approval,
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
        var narrative = approval == null || approval.narrativeRevision == null ? null : candidate(id)
            .filter(item -> item.revision.equals(approval.narrativeRevision))
            .orElseThrow(() -> AnalysisJobs.invalid("The narrative has changed. Reload and review it before publishing."))
            .content;

        int inserted = database.sql("""
            insert into published_report(analysis_id,deterministic_content,narrative,narrative_sources)
            values(:id,cast(:content as jsonb),:narrative,cast(:sources as jsonb))
            on conflict(analysis_id) do nothing
            """).param("id", id).param("content", jobs.encode(draft(caller, analysis)))
            .param("narrative", narrative == null ? null : narrative.narrative)
            .param("sources", jobs.encode(narrative == null ? List.of() : narrative.sources)).update();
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

    Optional<Report> published(String id) {
        return database.sql("select analysis_id,deterministic_content,narrative,narrative_sources from published_report where analysis_id=:id")
            .param("id", id).query((row, index) -> publishedReport(row)).optional();
    }

    private Optional<Candidate> candidate(String id) {
        return database.sql("select revision,narrative,sources from report_narrative_draft where analysis_id=:id")
            .param("id", id).query((row, index) -> new Candidate(row.getString("revision"),
                new Narrative(row.getString("narrative"), sources(row.getString("sources"))))).optional()
            .filter(item -> item.content.sources.stream().allMatch(source -> source instanceof Map<?, ?> map
                && map.get("translation") instanceof String && map.get("section") instanceof String
                && map.get("language") instanceof String));
    }

    private List<?> sources(String value) {
        try {
            return json.readValue(value, List.class);
        } catch (JsonProcessingException exception) {
            throw new IllegalStateException("Invalid narrative citations", exception);
        }
    }

    private Report publishedReport(ResultSet row) throws SQLException {
        return report(row.getString("analysis_id"), "PUBLISHED", decode(row.getString("deterministic_content")),
            new Candidate(null, new Narrative(row.getString("narrative"), sources(row.getString("narrative_sources")))));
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

    private static Report report(String analysis, String status, Content content, Candidate candidate) {
        String reportId = UUID.nameUUIDFromBytes(("report:" + analysis).getBytes(StandardCharsets.UTF_8)).toString();
        return new Report(reportId, analysis, status, content, candidate == null ? null : candidate.content.narrative,
            candidate == null ? List.of() : candidate.content.sources, candidate == null ? null : candidate.revision);
    }
}
