CREATE TABLE measurement (
  analysis_ref text PRIMARY KEY,
  patient_ref text NOT NULL,
  exam_ref text NOT NULL,
  exam_date date NOT NULL,
  volume_cm3 double precision NOT NULL CHECK (volume_cm3 >= 0),
  model_version text NOT NULL,
  recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX measurement_patient ON measurement (patient_ref, exam_ref, recorded_at DESC);
