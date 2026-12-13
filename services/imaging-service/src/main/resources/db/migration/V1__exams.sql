CREATE TABLE exam (id text PRIMARY KEY, patient_ref text NOT NULL, exam_date date NOT NULL, created_at timestamptz NOT NULL);
CREATE INDEX exam_patient_date ON exam(patient_ref, exam_date);
CREATE TABLE exam_sequences (
    exam_id text PRIMARY KEY REFERENCES exam(id),
    content jsonb NOT NULL CHECK (jsonb_array_length(content)=4)
);
