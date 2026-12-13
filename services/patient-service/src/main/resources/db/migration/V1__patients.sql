CREATE TABLE patient (
  id text PRIMARY KEY,
  external_subject_ref text NOT NULL UNIQUE,
  owner_doctor_ref text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX patient_owner ON patient (owner_doctor_ref);
INSERT INTO patient (id, external_subject_ref, owner_doctor_ref) VALUES
  ('patient-demo-a', '00000000-0000-4000-8000-000000000021', '00000000-0000-4000-8000-000000000011'),
  ('patient-demo-b', '00000000-0000-4000-8000-000000000022', '00000000-0000-4000-8000-000000000012');
