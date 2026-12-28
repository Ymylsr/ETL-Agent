CREATE DATABASE IF NOT EXISTS etl_samples;
CREATE TABLE IF NOT EXISTS etl_samples.access_log(event_id bigint PRIMARY KEY,latency_raw varchar(32),contact varchar(100));
INSERT IGNORE INTO etl_samples.access_log VALUES(1,'125','demo@example.invalid'),(2,'125ms','sample@example.invalid');
GRANT SELECT ON etl_samples.* TO 'etl_read'@'%';
