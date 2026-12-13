package org.brained.common;

import java.util.Map;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestControllerAdvice
public class Api {
    public record Error(String error, String message, Map<String, Object> details) {}
    public static class Failure extends RuntimeException {
        public final int status;
        public final String code;
        public final Map<String, Object> details;
        public Failure(int status, String code, String message) {
            this(status, code, message, Map.of());
        }
        public Failure(int status, String code, String message, Map<String, Object> details) {
            super(message);
            this.status = status;
            this.code = code;
            this.details = details;
        }
    }

    @ExceptionHandler(Failure.class)
    ResponseEntity<Error> fail(Failure issue) {
        return ResponseEntity.status(issue.status).body(new Error(issue.code, issue.getMessage(), issue.details));
    }

    @ExceptionHandler({IllegalArgumentException.class, org.springframework.web.bind.ServletRequestBindingException.class,
        org.springframework.http.converter.HttpMessageNotReadableException.class,
        org.springframework.web.method.annotation.MethodArgumentTypeMismatchException.class})
    ResponseEntity<Error> malformed(Exception ignored) {
        return fail(new Failure(422, "INVALID_REQUEST", "Invalid API request."));
    }

    public static Failure missing() { return new Failure(404, "NOT_FOUND", "Resource not found."); }
    public static Failure forbidden() { return new Failure(403, "FORBIDDEN", "Access to this resource is forbidden."); }
    public static void require(boolean allowed) { if (!allowed) throw forbidden(); }
    public static String id() { return UUID.randomUUID().toString(); }

    public static boolean role(Jwt user, String role) {
        var realm = user.getClaimAsMap("realm_access");
        return realm != null && realm.get("roles") instanceof java.util.List<?> roles && roles.contains(role);
    }

    public static boolean doctor(Jwt user) { return role(user, "DOCTOR") && !role(user, "ADMIN"); }
    public static boolean patient(Jwt user) { return role(user, "PATIENT") && !role(user, "ADMIN"); }
    public static boolean worker(Jwt user) {
        return "analysis-worker".equals(user.getClaimAsString("azp")) && role(user, "PROCESSOR");
    }

    @RestController
    static class Health {
        @GetMapping("/api/v1/health")
        Map<String, String> health() { return Map.of("status", "ok"); }
    }
}
