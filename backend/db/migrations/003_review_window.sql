-- New stories wait this long for an admin before going live on their own. 0 publishes immediately.
INSERT INTO settings(key,value) VALUES ('review_window_minutes','10') ON CONFLICT DO NOTHING;
