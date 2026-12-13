CREATE TABLE analysis (
  id text PRIMARY KEY,
  exam_ref text NOT NULL,
  patient_ref text NOT NULL,
  exam_date date NOT NULL,
  owner_ref text NOT NULL,
  processing_status text NOT NULL CHECK (processing_status IN ('QUEUED','PROCESSING','COMPLETED','FAILED')),
  review_status text NOT NULL DEFAULT 'PENDING' CHECK (review_status IN ('PENDING','APPROVED','REJECTED')),
  created_at timestamptz NOT NULL DEFAULT now(),
  started_at timestamptz,
  completed_at timestamptz,
  error_code text,
  attempt_count integer NOT NULL DEFAULT 1,
  segmentation_model_version text,
  preprocessing_version text,
  result jsonb,
  sequences jsonb NOT NULL,
  correlation_id text NOT NULL,
  measurement_sent boolean NOT NULL DEFAULT false,
  CHECK ((processing_status='COMPLETED') = (result IS NOT NULL))
);
CREATE UNIQUE INDEX one_active_analysis ON analysis(exam_ref) WHERE processing_status IN ('QUEUED','PROCESSING');
CREATE INDEX queued_analysis ON analysis(created_at) WHERE processing_status='QUEUED';
CREATE TABLE review (
  analysis_id text PRIMARY KEY REFERENCES analysis(id),
  decision text NOT NULL,
  comment text,
  doctor_ref text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE audit_event (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  actor text NOT NULL, action text NOT NULL, resource_type text NOT NULL,
  resource_id text NOT NULL, outcome text NOT NULL,
  correlation_id text NOT NULL, timestamp_utc timestamptz NOT NULL DEFAULT now()
);
CREATE FUNCTION forbid_audit_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_event is append-only';
END
$$;
CREATE TRIGGER audit_no_mutation BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_event
FOR EACH STATEMENT EXECUTE FUNCTION forbid_audit_mutation();
