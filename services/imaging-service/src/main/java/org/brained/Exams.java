package org.brained;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.security.DigestInputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.SQLException;
import java.time.*;
import java.util.*;
import org.brained.common.Api;
import org.brained.common.PlatformClient;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/v1/exams")
class Exams {
    private static final List<String> TYPES = List.of("T1", "T1CE", "T2", "FLAIR");
    private final JdbcClient db;
    private final TransactionTemplate transaction;
    private final ObjectMapper json;
    private final PlatformClient patients;
    private final PlatformClient analyses;
    private final ExamStorage objects;
    Exams(JdbcClient db, TransactionTemplate transaction, ObjectMapper json, ExamStorage objects,
          @Value("${PATIENT_URL:http://patient:8080}") String patient,
          @Value("${ANALYSIS_URL:http://analysis:8080}") String analysis) {
        this.db = db;
        this.transaction = transaction;
        this.json = json;
        this.objects = objects;
        patients = new PlatformClient(patient, Duration.ofSeconds(10));
        analyses = new PlatformClient(analysis, Duration.ofSeconds(10));
    }

    @PostMapping(consumes = "multipart/form-data")
    @ResponseStatus(HttpStatus.CREATED)
    Exam upload(@AuthenticationPrincipal Jwt caller, @RequestParam("patient_ref") String patient,
                @RequestParam("exam_date") String day, @RequestParam MultiValueMap<String, MultipartFile> files)
        throws IOException {
        Api.require(Api.doctor(caller));
        patients.get("/api/v1/patients/{id}", caller, patient);
        LocalDate date;
        try { date = LocalDate.parse(day); }
        catch (java.time.format.DateTimeParseException error) { throw new IllegalArgumentException("exam_date"); }
        var id = Api.id();
        var received = new ArrayList<Sequence>();
        var missing = TYPES.stream().filter(type -> files.get(type) == null || files.get(type).isEmpty()).toList();
        if (!missing.isEmpty())
            throw new Api.Failure(422, "MISSING_SEQUENCE", "All four sequences are required.", Map.of("sequences", missing));
        NiftiGeometry first = null;
        for (var type : TYPES) {
            var parts = files.get(type);
            if (parts.size() != 1) throw new Api.Failure(422, "INVALID_REQUEST", "Supply one file per sequence.");
            var file = parts.getFirst();
            var grid = NiftiGeometry.read(file);
            if (first == null) first = grid;
            else first.requireSameGrid(grid);
            var sequence = Api.id();
            String suffix = file.getOriginalFilename().toLowerCase(Locale.ROOT).endsWith(".gz") ? ".nii.gz" : ".nii";
            received.add(new Sequence(sequence, id, type, "exams/" + id + "/" + type + suffix,
                grid.dimensions(), grid.voxelSpacing(), grid.affine(), checksum(file)));
        }
        var uploaded = new ArrayList<String>();
        try {
            for (var sequence : received) {
                var file = files.getFirst(sequence.sequenceType());
                try (var bytes = file.getInputStream()) {
                    objects.put(sequence.storageKey(), bytes, file.getSize());
                }
                uploaded.add(sequence.storageKey());
            }
            return transaction.execute(status -> {
                var now = Instant.now().truncatedTo(java.time.temporal.ChronoUnit.MICROS);
                db.sql("insert into exam(id,patient_ref,exam_date,created_at) values(:id,:p,:d,:c)")
                    .param("id", id).param("p", patient).param("d", date).param("c", java.sql.Timestamp.from(now)).update();
                db.sql("insert into exam_sequences(exam_id, content) values(:id,cast(:content as jsonb))")
                    .param("id", id).param("content", write(received)).update();
                return new Exam(id, patient, date, now, received);
            });
        } catch (RuntimeException | IOException error) {
            uploaded.forEach(objects::delete);
            throw error;
        }
    }

    @GetMapping("/{id}")
    Exam one(@AuthenticationPrincipal Jwt caller, @PathVariable String id) {
        Api.require(Api.doctor(caller) || Api.patient(caller));
        var exam = db.sql("""
            select id,patient_ref,exam_date,created_at,content from exam join exam_sequences on id=exam_id
            where id=:id
            """).param("id", id).query((rs, row) -> fromRow(rs)).optional().orElseThrow(Api::missing);
        patients.get("/api/v1/patients/{id}", caller, exam.patientRef());
        return exam;
    }

    @GetMapping
    List<Exam> list(@AuthenticationPrincipal Jwt caller, @RequestParam("patient_ref") String patient) {
        Api.require(Api.doctor(caller) || Api.patient(caller));
        patients.get("/api/v1/patients/{id}", caller, patient);
        return db.sql("""
            select id,patient_ref,exam_date,created_at,content from exam join exam_sequences on id=exam_id
            where patient_ref=:p order by exam_date desc, id
            """).param("p", patient).query((rs, row) -> fromRow(rs)).list();
    }

    @GetMapping(value = "/{id}/flair.nii.gz", produces = "application/octet-stream")
    org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody flair(
            @AuthenticationPrincipal Jwt caller, @PathVariable String id,
            @RequestParam(value = "analysis_id", required = false) String analysisId) {
        var exam = one(caller, id);
        if (!Api.doctor(caller)) {
            Api.require(analysisId != null && !analysisId.isBlank());
            var report = analyses.get("/api/v1/analyses/{id}/report", caller, analysisId);
            Api.require("PUBLISHED".equals(report.get("status"))
                && report.get("deterministic_content") instanceof Map<?, ?> content
                && exam.id().equals(content.get("exam_ref")));
        }
        String key = exam.sequences().stream().filter(item -> item.sequenceType().equals("FLAIR"))
            .findFirst().orElseThrow(Api::missing).storageKey();
        var stream = objects.open(key);
        return response -> { try (stream) { stream.transferTo(response); } };
    }

    private Exam fromRow(java.sql.ResultSet row) throws SQLException {
        try {
            return new Exam(row.getString(1), row.getString(2), row.getObject(3, LocalDate.class),
                row.getTimestamp(4).toInstant(), json.readValue(row.getString(5),
                new com.fasterxml.jackson.core.type.TypeReference<List<Sequence>>() {}));
        } catch (IOException error) {
            throw new SQLException("Stored exam metadata is invalid.", error);
        }
    }

    private String write(Object value) {
        try { return json.writeValueAsString(value); }
        catch (IOException error) { throw new IllegalStateException(error); }
    }

    private String checksum(MultipartFile file) throws IOException {
        try (var in = new DigestInputStream(file.getInputStream(), MessageDigest.getInstance("SHA-256"))) {
            in.transferTo(java.io.OutputStream.nullOutputStream());
            return HexFormat.of().formatHex(in.getMessageDigest().digest());
        } catch (NoSuchAlgorithmException error) {
            throw new IllegalStateException(error);
        }
    }

    record Exam(String id, String patientRef, LocalDate examDate, Instant createdAt, List<Sequence> sequences) {}
    record Sequence(String id, String examId, String sequenceType, String storageKey,
                    int[] dimensions, double[] voxelSpacing, double[][] affine, String sha256) {}
}
