package org.brained;

import io.minio.*;
import java.io.InputStream;
import org.brained.common.Api;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

interface ExamStorage {
    void put(String key, InputStream bytes, long size);
    InputStream open(String key);
    void delete(String key);
}

@Component
class MinioExamStorage implements ExamStorage {
    private final MinioClient client;
    private final String bucket;

    MinioExamStorage(@Value("${S3_ENDPOINT}") String url, @Value("${S3_ACCESS_KEY}") String access,
                    @Value("${S3_SECRET_KEY}") String secret, @Value("${S3_BUCKET:brained}") String bucket) {
        client = MinioClient.builder().endpoint(url).credentials(access, secret).build();
        this.bucket = bucket;
    }

    public void put(String key, InputStream bytes, long size) {
        try {
            client.putObject(PutObjectArgs.builder().bucket(bucket).object(key)
                .contentType("application/octet-stream").stream(bytes, size, -1).build());
        } catch (Exception error) {
            throw new Api.Failure(503, "STORAGE_UNAVAILABLE", "Private object storage is unavailable.");
        }
    }

    public void delete(String key) {
        try {
            client.removeObject(RemoveObjectArgs.builder().bucket(bucket).object(key).build());
        } catch (Exception error) {
            org.slf4j.LoggerFactory.getLogger(getClass()).warn("Failed to roll back an exam object");
        }
    }

    public InputStream open(String key) {
        try {
            return client.getObject(GetObjectArgs.builder().bucket(bucket).object(key).build());
        } catch (Exception error) {
            throw new Api.Failure(503, "STORAGE_UNAVAILABLE", "Private object storage is unavailable.");
        }
    }
}
