package org.brained;

import io.minio.*;
import java.io.IOException;
import java.nio.file.*;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.Executors;
import org.brained.common.PlatformClient;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.core.NestedExceptionUtils;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.MediaType;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.web.client.RestClientResponseException;

@Component
class AnalysisWorker {
    private static final org.slf4j.Logger LOG = LoggerFactory.getLogger(AnalysisWorker.class);
    private final AnalysisJobs jobs;
    private final PlatformClient segmentation;
    private final PlatformClient classifier;
    private final boolean classifierMaskGuided;
    private final PlatformClient oidc;
    private final PlatformClient dashboard;
    private final MinioClient objects;
    private final String bucket;
    private final String secret;
    private final int concurrency;
    private final long staleSeconds;
    private final java.util.concurrent.ExecutorService workers;

    AnalysisWorker(AnalysisJobs jobs,
       @Value("${SEGMENTATION_URL:http://segmentation:8101}") String segmentation,
       @Value("${CLASSIFICATION_URL:}") String classification,
       @Value("${CLASSIFIER_MASK_GUIDED:false}") boolean classifierMaskGuided,
       @Value("${OIDC_INTERNAL:http://keycloak:8180/realms/brained}") String oidc,
       @Value("${DASHBOARD_URL:http://dashboard:8080}") String dashboard,
       @Value("${S3_ENDPOINT}") String storage, @Value("${S3_ACCESS_KEY}") String access,
       @Value("${S3_SECRET_KEY}") String key, @Value("${S3_BUCKET:brained}") String bucket,
       @Value("${WORKER_CLIENT_SECRET}") String secret, @Value("${WORKER_CONCURRENCY:1}") int concurrency,
       @Value("${SEGMENTATION_TIMEOUT_SECONDS:300}") long segmentationTimeoutSeconds,
       @Value("${WORKER_STALE_SECONDS:600}") long staleSeconds) {
        this.jobs = jobs;
        this.segmentation = new PlatformClient(segmentation, Duration.ofSeconds(segmentationTimeoutSeconds));
        this.classifier = classification.isBlank() ? null : new PlatformClient(classification, Duration.ofSeconds(15));
        this.classifierMaskGuided = classifierMaskGuided;
        this.oidc = new PlatformClient(oidc, Duration.ofSeconds(10));
        this.dashboard = new PlatformClient(dashboard, Duration.ofSeconds(10));
        this.objects = MinioClient.builder().endpoint(storage).credentials(access, key).build();
        this.bucket = bucket;
        this.secret = secret;
        this.concurrency = concurrency;
        this.staleSeconds = staleSeconds;
        this.workers = Executors.newFixedThreadPool(concurrency);
    }

    @EventListener(ApplicationReadyEvent.class)
    @Scheduled(fixedDelay = 30_000, initialDelay = 30_000)
    void recover() { jobs.recover(staleSeconds); }

    @jakarta.annotation.PreDestroy
    void shutdown() { workers.shutdownNow(); }

    @Scheduled(fixedDelayString = "${WORKER_POLL_MS:750}", initialDelay = 1500)
    void poll() {
        jobs.claim(concurrency).ifPresent(row -> workers.submit(() -> process(row)));
        jobs.measurement().ifPresent(row -> {
            try {
                var view = row.view();
                dashboard.client().post().uri("/internal/measurements")
                    .headers(headers -> headers.setBearerAuth(token()))
                    .body(Map.of("analysis_id", view.id(), "patient_ref", row.patient(), "exam_ref", view.examRef(),
                        "date", row.date().toString(), "volume_cm3", view.result().get("volume_cm3"),
                        "segmentation_model_version", view.segmentationModelVersion()))
                    .retrieve().toBodilessEntity();
                jobs.acknowledge(view.id());
            } catch (RuntimeException error) {
                LOG.warn("Dashboard update pending for analysis {}", row.view().id());
            }
        });
    }

    String token() {
        var form = new LinkedMultiValueMap<String, String>();
        form.add("grant_type", "client_credentials");
        form.add("client_id", "analysis-worker");
        form.add("client_secret", secret);
        Map<?, ?> response = oidc.client().post().uri("/protocol/openid-connect/token")
            .contentType(MediaType.APPLICATION_FORM_URLENCODED).body(form).retrieve().body(Map.class);
        return (String) Objects.requireNonNull(response).get("access_token");
    }

    java.io.InputStream openMask(String key) {
        try {
            return objects.getObject(GetObjectArgs.builder().bucket(bucket).object(key).build());
        } catch (Exception error) {
            throw new org.brained.common.Api.Failure(503, "STORAGE_UNAVAILABLE", "Private object storage is unavailable.");
        }
    }

    private void process(AnalysisJobs.Row row) {
        long start = System.nanoTime();
        try {
            var inference = infer(row);
            Map<?, ?> output = inference.segmentation();
            var prediction = inference.classification();
            Map<?, ?> provenance = (Map<?, ?>) output.get("provenance");
            Map<?, ?> measurements = (Map<?, ?>) output.get("measurements");
            String version = (String) provenance.get("version");
            String preprocessing = (String) provenance.get("preprocessing_version");
            Map<String, Object> model = new LinkedHashMap<>();
            model.put("segmentation_model", provenance.get("model"));
            model.put("segmentation_version", version);
            model.put("weights_sha256", provenance.get("weights_sha256"));
            model.put("preprocessing_version", preprocessing);
            model.put("classification_model", prediction == null ? null : prediction.get("model"));
            model.put("classification_version", prediction == null ? null : prediction.get("version"));
            Map<String, Object> classification = new LinkedHashMap<>();
            classification.put("status", classifier == null ? "NOT_RUN" : prediction == null ? "FAILED" : "AVAILABLE");
            classification.put("tumor_type", prediction == null ? null : prediction.get("tumor_type"));
            classification.put("score", prediction == null ? null : prediction.get("score"));
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("volume_cm3", measurements.get("volume_cm3"));
            result.put("max_diameter_mm", measurements.get("max_diameter_mm"));
            result.put("region_volumes_cm3", measurements.get("region_volumes_cm3"));
            result.put("distances_mm", output.get("distances_mm"));
            result.put("classification", classification);
            result.put("model_info", model);
            jobs.finish(row, result, version, preprocessing, (String) Objects.requireNonNull(output.get("mask_key")), null);
            LOG.info("stage=segmentation outcome=COMPLETED analysis={} correlation={} latency_ms={} device={} inference_seconds={} cuda_peak_allocated_bytes={}",
                row.view().id(), row.correlation(), (System.nanoTime() - start) / 1_000_000,
                provenance.get("effective_device"), provenance.get("inference_seconds"), provenance.get("cuda_peak_allocated_bytes"));
        } catch (Exception error) {
            String code = "SEGMENTATION_FAILED";
            if (error instanceof RestClientResponseException remote) {
                try {
                    var payload = remote.getResponseBodyAs(Map.class);
                    if (payload != null && payload.get("error") instanceof String value
                        && Set.of("UNSUPPORTED_FORMAT", "GEOMETRY_MISMATCH", "INVALID_GEOMETRY", "MISSING_SEQUENCE").contains(value))
                        code = value;
                } catch (RuntimeException ignored) {
                    // An unavailable upstream can return a non-JSON error body.
                }
            }
            jobs.finish(row, null, null, null, null, code);
            LOG.warn("stage=segmentation outcome={} analysis={} correlation={} latency_ms={} cause={}",
                code, row.view().id(), row.correlation(), (System.nanoTime() - start) / 1_000_000,
                NestedExceptionUtils.getMostSpecificCause(error).getClass().getSimpleName());
        }
    }

    record Inference(Map<?, ?> segmentation, Map<?, ?> classification) {}

    private Inference infer(AnalysisJobs.Row row) throws Exception {
        var files = new LinkedMultiValueMap<String, Object>();
        var directory = Files.createTempDirectory("brained-analysis-");
        var paths = new ArrayList<Path>();
        try {
            for (Object value : row.sequences()) {
                Map<?, ?> item = (Map<?, ?>) value;
                String key = (String) item.get("storage_key");
                String type = (String) item.get("sequence_type");
                if (!Set.of("T1", "T1CE", "T2", "FLAIR").contains(type)) throw new IOException("Unknown sequence");
                Path path = directory.resolve(type + (key.endsWith(".gz") ? ".nii.gz" : ".nii"));
                paths.add(path);
                var digest = MessageDigest.getInstance("SHA-256");
                try (var object = objects.getObject(GetObjectArgs.builder().bucket(bucket).object(key).build());
                     var input = new java.security.DigestInputStream(object, digest)) {
                    Files.copy(input, path);
                }
                if (!HexFormat.of().formatHex(digest.digest()).equals(item.get("sha256")))
                    throw new IOException("Sequence checksum mismatch");
                files.add(type, new FileSystemResource(path));
            }
            var prediction = classifierMaskGuided ? null : classify(row, files.getFirst("T1CE"), null);
            var segmentationOutput = segmentation.client().post().uri("/api/v1/segmentations")
                .headers(headers -> headers.setBearerAuth(token())).header("X-Correlation-ID", row.correlation())
                .contentType(MediaType.MULTIPART_FORM_DATA).body(files).retrieve().body(Map.class);
            if (classifierMaskGuided && classifier != null) {
                Path mask = directory.resolve("classifier-mask.nii.gz");
                paths.add(mask);
                try (var object = objects.getObject(GetObjectArgs.builder().bucket(bucket)
                        .object((String) segmentationOutput.get("mask_key")).build())) {
                    Files.copy(object, mask);
                    prediction = classify(row, files.getFirst("T1CE"), new FileSystemResource(mask));
                } catch (Exception error) {
                    LOG.warn("stage=classification mask_unavailable analysis={} correlation={}",
                        row.view().id(), row.correlation());
                }
                if (prediction == null) prediction = classify(row, files.getFirst("T1CE"), null);
            }
            return new Inference(segmentationOutput, prediction);
        } finally {
            for (Path path : paths) Files.deleteIfExists(path);
            Files.deleteIfExists(directory);
        }
    }

    private Map<?, ?> classify(AnalysisJobs.Row row, Object t1ce, Object mask) {
        if (classifier == null) return null;
        try {
            var input = new LinkedMultiValueMap<String, Object>();
            input.add("T1CE", Objects.requireNonNull(t1ce));
            if (mask != null) input.add("mask", mask);
            var result = classifier.client().post().uri("/api/v1/classifications")
                .headers(headers -> headers.setBearerAuth(token())).header("X-Correlation-ID", row.correlation())
                .contentType(MediaType.MULTIPART_FORM_DATA).body(input).retrieve().body(Map.class);
            if (result == null || !(result.get("tumor_type") instanceof String)
                || !(result.get("score") instanceof Number)) {
                throw new IllegalStateException("Invalid classification response");
            }
            return result;
        } catch (RuntimeException error) {
            LOG.warn("stage=classification outcome=FAILED analysis={} correlation={}",
                row.view().id(), row.correlation());
            return null;
        }
    }
}
