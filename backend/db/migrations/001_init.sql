CREATE TABLE countries (
  id serial PRIMARY KEY, name text NOT NULL, iso2_code char(2) NOT NULL UNIQUE, iso3_code char(3) NOT NULL UNIQUE,
  slug text NOT NULL UNIQUE, flag_emoji text NOT NULL, is_active boolean NOT NULL DEFAULT true);
CREATE TABLE categories (id serial PRIMARY KEY, name text NOT NULL, slug text NOT NULL UNIQUE);
INSERT INTO categories(name,slug) VALUES ('World','world'),('Business','business'),('Technology','technology'),
  ('Sports','sports'),('Politics','politics'),('Entertainment','entertainment'),('Health','health'),('Science','science');

CREATE TABLE users (
  id serial PRIMARY KEY, name text NOT NULL, email text NOT NULL, password_hash text NOT NULL,
  role text NOT NULL DEFAULT 'user' CHECK (role IN ('user','admin')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive','suspended')),
  onboarded boolean NOT NULL DEFAULT false, intl_discovery boolean NOT NULL DEFAULT false,
  newspaper_view boolean NOT NULL DEFAULT false, token_version int NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(), last_active_at timestamptz);
CREATE UNIQUE INDEX users_email_uq ON users (lower(email));

CREATE TABLE user_countries (
  id serial PRIMARY KEY, user_id int NOT NULL REFERENCES users ON DELETE CASCADE,
  country_id int NOT NULL REFERENCES countries ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (user_id, country_id));
CREATE INDEX user_countries_country_ix ON user_countries(country_id);
CREATE TABLE user_categories (
  user_id int REFERENCES users ON DELETE CASCADE, category_id int REFERENCES categories ON DELETE CASCADE,
  PRIMARY KEY (user_id, category_id));
CREATE TABLE user_publishers (
  user_id int REFERENCES users ON DELETE CASCADE, publisher text NOT NULL, PRIMARY KEY (user_id, publisher));

CREATE TABLE news_sources (
  id serial PRIMARY KEY, name text NOT NULL, rss_url text NOT NULL, website_url text NOT NULL,
  source_country_id int NOT NULL REFERENCES countries, language text NOT NULL DEFAULT 'en',
  category_id int REFERENCES categories ON DELETE SET NULL, is_active boolean NOT NULL DEFAULT false,
  is_domestic boolean NOT NULL DEFAULT false, last_fetched_at timestamptz, last_success_at timestamptz,
  last_error text, consecutive_failures int NOT NULL DEFAULT 0, created_at timestamptz NOT NULL DEFAULT now());
CREATE UNIQUE INDEX news_sources_url_uq ON news_sources (lower(rss_url));
CREATE INDEX news_sources_country_ix ON news_sources(source_country_id);

CREATE TABLE ml_models (
  id serial PRIMARY KEY, version text NOT NULL UNIQUE, status text NOT NULL DEFAULT 'candidate'
    CHECK (status IN ('candidate','active','retired')),
  trained_at timestamptz NOT NULL, metrics jsonb NOT NULL);
CREATE UNIQUE INDEX ml_models_one_active ON ml_models (status) WHERE status='active';

CREATE TABLE articles (
  id serial PRIMARY KEY, source_id int REFERENCES news_sources ON DELETE SET NULL, publisher_name text NOT NULL,
  source_country_id int NOT NULL REFERENCES countries, news_country_id int REFERENCES countries,
  language text NOT NULL DEFAULT 'en', title text NOT NULL, summary text NOT NULL DEFAULT '',
  url text NOT NULL, canonical_url text NOT NULL UNIQUE, image_url text,
  published_at timestamptz NOT NULL, collected_at timestamptz NOT NULL DEFAULT now(),
  category_id int REFERENCES categories ON DELETE SET NULL,
  category_method text NOT NULL DEFAULT 'none' CHECK (category_method IN ('cnn','source','manual','none')),
  predicted_category_id int REFERENCES categories ON DELETE SET NULL, category_confidence real,
  model_version text,
  processing_status text NOT NULL DEFAULT 'pending'
    CHECK (processing_status IN ('pending','processed','unclassified','failed','duplicate')),
  moderation_status text NOT NULL DEFAULT 'published'
    CHECK (moderation_status IN ('published','reviewed','hidden','invalid')),
  duplicate_of int REFERENCES articles ON DELETE SET NULL, similarity real, deleted_at timestamptz,
  search tsvector GENERATED ALWAYS AS (to_tsvector('simple', title || ' ' || summary)) STORED);
CREATE INDEX articles_published_ix ON articles (published_at DESC);
CREATE INDEX articles_collected_ix ON articles (collected_at DESC);
CREATE INDEX articles_category_ix ON articles (category_id, published_at DESC);
CREATE INDEX articles_source_country_ix ON articles (source_country_id, published_at DESC);
CREATE INDEX articles_news_country_ix ON articles (news_country_id, published_at DESC);
CREATE INDEX articles_source_ix ON articles (source_id);
CREATE INDEX articles_dup_ix ON articles (duplicate_of);
CREATE INDEX articles_search_ix ON articles USING gin (search);

CREATE TABLE article_countries (
  article_id int REFERENCES articles ON DELETE CASCADE, country_id int REFERENCES countries ON DELETE CASCADE,
  method text NOT NULL CHECK (method IN ('text','domestic_feed','manual')), score real NOT NULL DEFAULT 1,
  PRIMARY KEY (article_id, country_id));
CREATE INDEX article_countries_country_ix ON article_countries(country_id, article_id);

CREATE TABLE article_events (
  id bigserial PRIMARY KEY, user_id int NOT NULL REFERENCES users ON DELETE CASCADE,
  article_id int NOT NULL REFERENCES articles ON DELETE CASCADE,
  event text NOT NULL CHECK (event IN ('click','read','outbound')), duration_seconds int NOT NULL DEFAULT 0,
  from_recommendation boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX article_events_user_ix ON article_events(user_id, created_at DESC);
CREATE INDEX article_events_article_ix ON article_events(article_id, created_at DESC);

CREATE TABLE recommendation_impressions (
  user_id int REFERENCES users ON DELETE CASCADE, article_id int REFERENCES articles ON DELETE CASCADE,
  shown_on date NOT NULL DEFAULT current_date, clicked_at timestamptz, PRIMARY KEY (user_id, article_id, shown_on));

CREATE TABLE source_fetches (
  id bigserial PRIMARY KEY, source_id int NOT NULL REFERENCES news_sources ON DELETE CASCADE,
  ok boolean NOT NULL, error text, items int NOT NULL DEFAULT 0, new_items int NOT NULL DEFAULT 0,
  duplicates int NOT NULL DEFAULT 0, created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX source_fetches_ix ON source_fetches(source_id, created_at DESC);

CREATE TABLE jobs (
  id serial PRIMARY KEY, type text NOT NULL, payload jsonb NOT NULL DEFAULT '{}',
  status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','succeeded','failed')),
  error text, result jsonb, retry_of int REFERENCES jobs ON DELETE SET NULL,
  created_by int REFERENCES users ON DELETE SET NULL, created_at timestamptz NOT NULL DEFAULT now(),
  started_at timestamptz, finished_at timestamptz);
CREATE INDEX jobs_status_ix ON jobs(status, id);

CREATE TABLE audit_logs (
  id bigserial PRIMARY KEY, admin_id int REFERENCES users ON DELETE SET NULL, action text NOT NULL,
  entity_type text, entity_id text, details jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX audit_logs_time_ix ON audit_logs(created_at DESC);

CREATE TABLE settings (key text PRIMARY KEY, value jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now());
INSERT INTO settings(key,value) VALUES ('duplicate_threshold','0.55'),('duplicate_window_hours','72'),
  ('collect_interval_minutes','30'),('classification_min_confidence','0.55'),('max_items_per_feed','50');

CREATE TABLE error_logs (
  id bigserial PRIMARY KEY, service text NOT NULL, message text NOT NULL, context jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX error_logs_time_ix ON error_logs(created_at DESC);
