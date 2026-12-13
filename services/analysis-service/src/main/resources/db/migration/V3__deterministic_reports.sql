CREATE TABLE published_report (
  analysis_id text PRIMARY KEY REFERENCES analysis(id),
  deterministic_content jsonb NOT NULL,
  published_at timestamptz NOT NULL DEFAULT now()
);
