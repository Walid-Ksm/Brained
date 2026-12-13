package org.brained;

import java.time.Instant;
import java.util.*;
import org.brained.common.Api;
import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.Jwt;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class PatientAccessTest {
    @Test void doctorAndPatientAreLimitedToTheirOwnRecord() {
        var repository = mock(PatientRecords.class);
        var record = new Patient();
        record.id = "id";
        record.ownerDoctorRef = "owner";
        record.externalSubjectRef = "patient";
        record.createdAt = Instant.now();
        when(repository.findById("id")).thenReturn(Optional.of(record));
        var service = new Patients(repository);
        assertEquals("id", service.get(jwt("owner", "DOCTOR"), "id").id());
        assertEquals("id", service.get(jwt("patient", "PATIENT"), "id").id());
        assertEquals(403, assertThrows(Api.Failure.class, () -> service.get(jwt("other", "PATIENT"), "id")).status);
        assertEquals(403, assertThrows(Api.Failure.class, () -> service.get(jwt("owner", "ADMIN", "DOCTOR"), "id")).status);
    }

    private Jwt jwt(String subject, String... roles) {
        return Jwt.withTokenValue("fixture").header("alg", "RS256").subject(subject)
            .claim("realm_access", Map.of("roles", List.of(roles))).build();
    }
}
