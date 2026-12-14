ALTER TABLE published_report ADD COLUMN narrative text;
ALTER TABLE published_report ADD COLUMN narrative_sources jsonb NOT NULL DEFAULT '[]';

CREATE TABLE report_narrative_draft (
  analysis_id text PRIMARY KEY REFERENCES analysis(id),
  revision text NOT NULL,
  narrative text NOT NULL,
  sources jsonb NOT NULL
);
