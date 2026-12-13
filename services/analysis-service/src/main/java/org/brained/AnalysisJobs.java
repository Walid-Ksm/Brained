package org.brained;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.sql.*;
import java.time.*;
import java.util.*;
import org.brained.common.Api;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;

@Repository
class AnalysisJobs {
    final JdbcClient db;
    final ObjectMapper json;
    AnalysisJobs(JdbcClient db, ObjectMapper json) { this.db = db; this.json = json; }

    record View(String id, String examRef, String processingStatus, String reviewStatus,
                Instant createdAt, Instant startedAt, Instant completedAt, String errorCode,
                int attemptCount, String segmentationModelVersion, String preprocessingVersion, Map<?, ?> result) {}
    record Row(View view, String patient, LocalDate date, String owner, List<?> sequences, String correlation) {}

    String encode(Object value) {
        try { return json.writeValueAsString(value); }
        catch (IOException error) { throw new IllegalArgumentException("Invalid result JSON.", error); }
    }

    private Row from(ResultSet row, int index) throws SQLException {
        try {
            var data = row.getString("result");
            View view = new View(row.getString("id"), row.getString("exam_ref"), row.getString("processing_status"),
                row.getString("review_status"), time(row, "created_at"), time(row, "started_at"),
                time(row, "completed_at"), row.getString("error_code"), row.getInt("attempt_count"),
                row.getString("segmentation_model_version"), row.getString("preprocessing_version"),
                data == null ? null : json.readValue(data, Map.class));
            return new Row(view, row.getString("patient_ref"), row.getObject("exam_date", LocalDate.class),
                row.getString("owner_ref"), json.readValue(row.getString("sequences"), List.class),
                row.getString("correlation_id"));
        } catch (IOException error) {
            throw new SQLException("Stored analysis JSON is invalid.", error);
        }
    }

    private Instant time(ResultSet row, String column) throws SQLException {
        var timestamp = row.getTimestamp(column);
        return timestamp != null ? timestamp.toInstant() : null;
    }

    Row get(String id) {
        return db.sql("select * from analysis where id=:id").param("id", id).query(this::from).optional()
            .orElseThrow(Api::missing);
    }

    View latest(String exam) {
        return db.sql("select * from analysis where exam_ref=:exam order by created_at desc,id limit 1")
            .param("exam", exam).query(this::from).optional().orElseThrow(Api::missing).view;
    }

    String mask(String id) {
        return db.sql("select mask_key from analysis where id=:id and mask_key is not null")
            .param("id", id).query(String.class).optional().orElseThrow(Api::missing);
    }

    @Transactional
    View create(String exam, String patient, LocalDate date, String owner, Object sequences, String correlation) {
        String id = Api.id();
        db.sql("""
            insert into analysis(id,exam_ref,patient_ref,exam_date,owner_ref,processing_status,sequences,correlation_id)
            values(:id,:exam,:patient,:date,:owner,'QUEUED',cast(:sequences as jsonb),:cid)
            """).param("id", id).param("exam", exam).param("patient", patient).param("date", date)
            .param("owner", owner).param("sequences", encode(sequences)).param("cid", correlation).update();
        audit(owner, "ANALYSIS_QUEUED", id, "SUCCESS", correlation);
        return get(id).view;
    }

    @Transactional
    View retry(String id, String actor, String correlation) {
        int changed = db.sql("""
            update analysis set processing_status='QUEUED', started_at=null, completed_at=null,
              error_code=null, attempt_count=attempt_count+1, correlation_id=:cid
            where id=:id and processing_status='FAILED'
            """).param("id", id).param("cid", correlation).update();
        if (changed == 0) throw invalid("Only a failed analysis can be retried.");
        audit(actor, "ANALYSIS_RETRIED", id, "SUCCESS", correlation);
        return get(id).view;
    }

    @Transactional
    View review(String id, String decision, String comment, String actor, String correlation) {
        if (!Set.of("APPROVED", "REJECTED").contains(decision))
            throw new Api.Failure(422, "INVALID_REQUEST", "Review decision must be APPROVED or REJECTED.");
        int changed = db.sql("""
            update analysis set review_status=:decision where id=:id and processing_status='COMPLETED'
            and review_status='PENDING'
            """).param("id", id).param("decision", decision).update();
        if (changed == 0) throw invalid("Review requires a completed analysis with pending review.");
        db.sql("insert into review(analysis_id,decision,comment,doctor_ref) values(:id,:d,:comment,:actor)")
            .param("id", id).param("d", decision).param("comment", comment).param("actor", actor).update();
        audit(actor, "ANALYSIS_" + decision, id, "SUCCESS", correlation);
        return get(id).view;
    }

    @Transactional
    Optional<Row> claim(int concurrency) {
        boolean lock = db.sql("select pg_try_advisory_xact_lock(441002)").query(Boolean.class).single();
        if (!lock || db.sql("select count(*) from analysis where processing_status='PROCESSING'")
                      .query(Long.class).single() >= concurrency) return Optional.empty();
        Optional<Row> job = db.sql("""
            update analysis set processing_status='PROCESSING', started_at=now()
            where id=(select id from analysis where processing_status='QUEUED'
              order by created_at, id limit 1 for update skip locked) returning *
            """).query(this::from).optional();
        job.ifPresent(row -> audit("analysis-worker", "ANALYSIS_STARTED", row.view.id, "SUCCESS", row.correlation));
        return job;
    }

    @Transactional
    void finish(Row row, Map<String, Object> result, String version, String preprocessing, String maskKey, String error) {
        int changed = db.sql("""
            update analysis set processing_status=:status, completed_at=now(), result=cast(:result as jsonb),
                error_code=:error, segmentation_model_version=:version, preprocessing_version=:preprocessing,
                mask_key=:mask
            where id=:id and attempt_count=:attempt and processing_status='PROCESSING'
            """).param("status", error == null ? "COMPLETED" : "FAILED")
            .param("result", result == null ? null : encode(result)).param("error", error)
            .param("version", version).param("preprocessing", preprocessing)
            .param("mask", maskKey)
            .param("id", row.view.id).param("attempt", row.view.attemptCount).update();
        if (changed != 0) audit("analysis-worker", error == null ? "ANALYSIS_COMPLETED" : "ANALYSIS_FAILED",
            row.view.id, error == null ? "SUCCESS" : error, row.correlation);
    }

    @Transactional
    void recover(long timeout) {
        var rows = db.sql("""
            update analysis set processing_status='FAILED', error_code='WORKER_RESTART', completed_at=now()
            where processing_status='PROCESSING' and started_at < now() - make_interval(secs=>:timeout)
            returning *
            """).param("timeout", timeout).query(this::from).list();
        rows.forEach(row -> audit("analysis-worker", "ANALYSIS_FAILED", row.view.id, "WORKER_RESTART", row.correlation));
    }

    Optional<Row> measurement() {
        return db.sql("""
            select * from analysis where processing_status='COMPLETED' and not measurement_sent
            order by completed_at limit 1
            """).query(this::from).optional();
    }

    void acknowledge(String id) {
        db.sql("update analysis set measurement_sent=true where id=:id").param("id", id).update();
    }

    List<Map<String, Object>> audits() {
        return db.sql("""
            select actor, action, resource_type, resource_id, outcome, correlation_id, timestamp_utc
            from audit_event order by id desc limit 100
            """).query().listOfRows();
    }

    void audit(String actor, String action, String id, String outcome, String correlation) {
        db.sql("""
            insert into audit_event(actor,action,resource_type,resource_id,outcome,correlation_id)
            values(:actor,:action,'analysis',:id,:outcome,:cid)
            """).param("actor", actor).param("action", action).param("id", id)
            .param("outcome", outcome).param("cid", correlation).update();
    }

    static Api.Failure invalid(String reason) { return new Api.Failure(409, "INVALID_STATE", reason); }
    static Api.Failure active() { return new Api.Failure(409, "ANALYSIS_ACTIVE", "An active analysis already exists for this exam."); }
}
