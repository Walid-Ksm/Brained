package org.brained;

import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.List;
import org.brained.common.Api;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/patients")
class Patients {
    private final PatientRecords repository;
    Patients(PatientRecords repository) { this.repository = repository; }

    @GetMapping
    List<PatientView> list(@AuthenticationPrincipal Jwt caller) {
        Api.require(Api.doctor(caller) || Api.patient(caller));
        var own = Api.doctor(caller) ? repository.findByOwnerDoctorRefOrderById(caller.getSubject())
            : repository.findByExternalSubjectRefOrderById(caller.getSubject());
        return own.stream().map(PatientView::of).toList();
    }

    @GetMapping("/{id}")
    PatientView get(@AuthenticationPrincipal Jwt caller, @PathVariable String id) {
        Api.require(Api.doctor(caller) || Api.patient(caller));
        var patient = repository.findById(id).orElseThrow(Api::missing);
        Api.require((Api.doctor(caller) && caller.getSubject().equals(patient.ownerDoctorRef))
            || (Api.patient(caller) && caller.getSubject().equals(patient.externalSubjectRef)));
        return PatientView.of(patient);
    }

    record PatientView(String id, String externalSubjectRef, String ownerDoctorRef, Instant createdAt) {
        static PatientView of(Patient patient) {
            return new PatientView(patient.id, patient.externalSubjectRef, patient.ownerDoctorRef, patient.createdAt);
        }
    }
}

@Entity
@Table(name = "patient")
class Patient {
    @Id String id;
    String externalSubjectRef;
    String ownerDoctorRef;
    Instant createdAt;
    protected Patient() {}
}

interface PatientRecords extends JpaRepository<Patient, String> {
    List<Patient> findByOwnerDoctorRefOrderById(String doctor);
    List<Patient> findByExternalSubjectRefOrderById(String patient);
}
