-- Tambat — skema inti
-- Lihat: docs SRS di vault Obsidian untuk rasionalisasi tiap keputusan.

CREATE TABLE task (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  repo          STRING      NOT NULL,
  goal          STRING      NOT NULL,
  plan          JSONB,
  status        STRING      NOT NULL DEFAULT 'pending',
  lease_owner   STRING,
  lease_expires TIMESTAMPTZ,
  reused_from   UUID,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  INDEX idx_claimable (status, lease_expires)
);

CREATE TABLE step (
  task_id   UUID   NOT NULL REFERENCES task(id) ON DELETE CASCADE,
  seq       INT    NOT NULL,
  action    STRING NOT NULL,
  input     JSONB  NOT NULL,
  output    JSONB,
  rationale STRING,
  status    STRING NOT NULL,
  worker    STRING NOT NULL,
  provider  STRING NOT NULL,
  ts        TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (task_id, seq)
);

CREATE TABLE run_memory (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  repo       STRING       NOT NULL,
  summary    STRING       NOT NULL,
  approach   JSONB        NOT NULL,
  outcome    STRING       NOT NULL,
  step_count INT          NOT NULL,
  embedding  VECTOR(1024),
  created_at TIMESTAMPTZ  NOT NULL DEFAULT now(),
  VECTOR INDEX idx_sem (embedding)
);
