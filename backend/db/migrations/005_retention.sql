-- News older than this is removed so the database stops growing. Saved articles are kept. 0 keeps everything.
INSERT INTO settings(key,value) VALUES ('retention_days','30') ON CONFLICT DO NOTHING;
