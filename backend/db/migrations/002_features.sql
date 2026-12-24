-- Country removed by the site owner (reversible from Admin > Countries).
UPDATE countries SET is_active=false WHERE iso2_code='IL';
DELETE FROM news_sources WHERE source_country_id IN (SELECT id FROM countries WHERE iso2_code='IL');
UPDATE articles SET deleted_at=now() WHERE deleted_at IS NULL
  AND source_country_id IN (SELECT id FROM countries WHERE iso2_code='IL');

ALTER TABLE users ADD COLUMN email_verified boolean NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN digest boolean NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN last_digest_on date;
ALTER TABLE users ADD COLUMN languages text[] NOT NULL DEFAULT '{}';
UPDATE users SET email_verified=true WHERE role='admin';

CREATE TABLE auth_tokens (
  token_hash text PRIMARY KEY, user_id int NOT NULL REFERENCES users ON DELETE CASCADE,
  purpose text NOT NULL CHECK (purpose IN ('verify','reset')), expires_at timestamptz NOT NULL, used_at timestamptz);
CREATE INDEX auth_tokens_user_ix ON auth_tokens(user_id, purpose);

CREATE TABLE bookmarks (
  user_id int REFERENCES users ON DELETE CASCADE, article_id int REFERENCES articles ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (user_id, article_id));

INSERT INTO settings(key,value) VALUES ('digest_hour_utc','2') ON CONFLICT DO NOTHING;
