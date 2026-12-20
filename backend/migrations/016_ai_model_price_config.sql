-- Admin-editable AI model price configuration (USD / 1M tokens, stored as
-- integer micros). Prices only affect cost estimation and budget metering;
-- they never change model routing. Additive only; no existing data touched.

CREATE TABLE IF NOT EXISTS ai_model_prices (
  id BIGSERIAL PRIMARY KEY,
  model_api_id VARCHAR(120) NOT NULL,
  display_name VARCHAR(120) NOT NULL,
  cached_input_price_micros BIGINT NOT NULL CHECK (cached_input_price_micros > 0),
  input_miss_price_micros BIGINT NOT NULL CHECK (input_miss_price_micros > 0),
  output_price_micros BIGINT NOT NULL CHECK (output_price_micros > 0),
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  version INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_by INTEGER NOT NULL REFERENCES users(id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_ai_model_prices_active_api_id
  ON ai_model_prices (model_api_id) WHERE is_active;
CREATE INDEX IF NOT EXISTS ix_ai_model_prices_active
  ON ai_model_prices (is_active);

CREATE TABLE IF NOT EXISTS ai_model_price_history (
  id BIGSERIAL PRIMARY KEY,
  price_id BIGINT NOT NULL REFERENCES ai_model_prices(id),
  model_api_id VARCHAR(120) NOT NULL,
  display_name VARCHAR(120) NOT NULL,
  cached_input_price_micros BIGINT NOT NULL,
  input_miss_price_micros BIGINT NOT NULL,
  output_price_micros BIGINT NOT NULL,
  is_active BOOLEAN NOT NULL,
  version INTEGER NOT NULL,
  change_type VARCHAR(20) NOT NULL,
  changed_by INTEGER NOT NULL REFERENCES users(id),
  changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_ai_model_price_history_price
  ON ai_model_price_history (price_id, changed_at);

ALTER TABLE ai_usage_events ADD COLUMN IF NOT EXISTS price_cached_input_micros BIGINT NOT NULL DEFAULT 0;
ALTER TABLE ai_usage_events ADD COLUMN IF NOT EXISTS price_input_miss_micros BIGINT NOT NULL DEFAULT 0;
ALTER TABLE ai_usage_events ADD COLUMN IF NOT EXISTS price_output_micros BIGINT NOT NULL DEFAULT 0;
ALTER TABLE ai_usage_events ADD COLUMN IF NOT EXISTS prompt_cache_hit_tokens INTEGER;
ALTER TABLE ai_usage_events ADD COLUMN IF NOT EXISTS prompt_cache_miss_tokens INTEGER;
