package org.brained;

import java.time.*;
import java.util.*;
import org.brained.common.Api;
import org.brained.common.PlatformClient;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;

@RestController
class Analyses {
    private final AnalysisJobs jobs;
    private final PlatformClient imaging;
    private final PlatformClient patients;
    private final AnalysisWorker worker;
    private final Reports reports;
    Analyses(AnalysisJobs jobs, AnalysisWorker worker, Reports reports,
             @Value("${IMAGING_URL:http://imaging:8080}") String imaging,
             @Value("${PATIENT_URL:http://patient:8080}") String patient) {
        this.jobs = jobs;
        this.worker = worker;
        this.reports = reports;
        this.imaging = new PlatformClient(imaging, Duration.ofSeconds(10));
        this.patients = new PlatformClient(patient, Duration.ofSeconds(10));
    }

    @PostMapping("/api/v1/analyses")
    @ResponseStatus(HttpStatus.ACCEPTED)
    AnalysisJobs.View create(@AuthenticationPrincipal Jwt caller, @RequestBody Create body,
        @RequestHeader(value="X-Correlation-ID", required=false) String cid) {
        Api.require(Api.doctor(caller));
        if (body.examId == null || body.examId.isBlank()) throw new IllegalArgumentException("exam_id");
        var exam = imaging.get("/api/v1/exams/{id}", caller, body.examId);
        try {
            return jobs.create(body.examId, (String) exam.get("patient_ref"), LocalDate.parse((String) exam.get("exam_date")),
                caller.getSubject(), exam.get("sequences"), correlation(cid));
        } catch (DuplicateKeyException error) { throw AnalysisJobs.active(); }
    }

    @GetMapping("/api/v1/analyses/{id}")
    AnalysisJobs.View get(@AuthenticationPrincipal Jwt caller, @PathVariable String id) {
        Api.require(Api.doctor(caller) || Api.patient(caller));
        var job = jobs.get(id);
        patients.get("/api/v1/patients/{id}", caller, job.patient());
        return job.view();
    }

    @GetMapping("/api/v1/analyses")
    AnalysisJobs.View latest(@AuthenticationPrincipal Jwt caller, @RequestParam("exam_id") String exam) {
        Api.require(Api.doctor(caller));
        imaging.get("/api/v1/exams/{id}", caller, exam);
        return jobs.latest(exam);
    }

    @GetMapping(value = "/api/v1/analyses/{id}/mask.nii.gz", produces = "application/octet-stream")
    org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody mask(
            @AuthenticationPrincipal Jwt caller, @PathVariable String id) {
        Api.require(Api.doctor(caller) || Api.patient(caller));
        patients.get("/api/v1/patients/{id}", caller, jobs.get(id).patient());
        if (!Api.doctor(caller) && reports.published(id).isEmpty()) throw Api.missing();
        var stream = worker.openMask(jobs.mask(id));
        return response -> { try (stream) { stream.transferTo(response); } };
    }

    @PostMapping("/api/v1/analyses/{id}/retry")
    @ResponseStatus(HttpStatus.ACCEPTED)
    AnalysisJobs.View retry(@AuthenticationPrincipal Jwt caller, @PathVariable String id,
        @RequestHeader(value="X-Correlation-ID", required=false) String cid) {
        requireDoctor(caller, id);
        try { return jobs.retry(id, caller.getSubject(), correlation(cid)); }
        catch (DuplicateKeyException error) { throw AnalysisJobs.active(); }
    }

    @PostMapping("/api/v1/analyses/{id}/review")
    AnalysisJobs.View review(@AuthenticationPrincipal Jwt caller, @PathVariable String id,
        @RequestBody Review review, @RequestHeader(value="X-Correlation-ID", required=false) String cid) {
        requireDoctor(caller, id);
        if (review.decision == null) throw new IllegalArgumentException("decision");
        return jobs.review(id, review.decision, review.comment, caller.getSubject(), correlation(cid));
    }

    @GetMapping("/api/v1/audit")
    List<Map<String, Object>> audit(@AuthenticationPrincipal Jwt caller) {
        Api.require(Api.role(caller, "ADMIN"));
        return jobs.audits();
    }

    private void requireDoctor(Jwt caller, String id) {
        Api.require(Api.doctor(caller));
        patients.get("/api/v1/patients/{id}", caller, jobs.get(id).patient());
    }

    private String correlation(String id) {
        try { return UUID.fromString(id).toString(); }
        catch (NullPointerException | IllegalArgumentException ignored) { return Api.id(); }
    }

    record Create(String examId) {}
    record Review(String decision, String comment) {}
}
