PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS zone (
 zone_id TEXT PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL,
 places INTEGER NOT NULL CHECK(places>0), coefficient REAL NOT NULL CHECK(coefficient>0)
) STRICT;
CREATE TABLE IF NOT EXISTS work_type (
 code TEXT PRIMARY KEY, name TEXT NOT NULL,
 periodicity TEXT NOT NULL CHECK(periodicity IN ('daily','weekly','monthly')),
 minutes_per_100_places REAL NOT NULL CHECK(minutes_per_100_places>0)
) STRICT;
CREATE TABLE IF NOT EXISTS zone_service (
 zone_id TEXT NOT NULL REFERENCES zone, service_code TEXT NOT NULL REFERENCES work_type,
 PRIMARY KEY(zone_id,service_code)
) STRICT;
CREATE TABLE IF NOT EXISTS tariff (
 zone_id TEXT NOT NULL REFERENCES zone, code TEXT NOT NULL,
 start_hour INTEGER NOT NULL CHECK(start_hour>=0),
 end_hour INTEGER NOT NULL CHECK(end_hour<=24 AND end_hour>start_hour),
 rate_cents INTEGER NOT NULL CHECK(rate_cents>=0),
 PRIMARY KEY(zone_id,code,start_hour)
) STRICT;
CREATE TABLE IF NOT EXISTS driver (driver_id TEXT PRIMARY KEY, name TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS vehicle (
 vehicle_id TEXT PRIMARY KEY, driver_id TEXT NOT NULL REFERENCES driver, plate TEXT NOT NULL UNIQUE
) STRICT;
CREATE TABLE IF NOT EXISTS parking_session (
 session_id TEXT PRIMARY KEY, vehicle_id TEXT NOT NULL REFERENCES vehicle,
 zone_id TEXT NOT NULL REFERENCES zone,
 entry TEXT NOT NULL CHECK(length(entry)=19 AND datetime(entry) IS NOT NULL),
 exit TEXT NOT NULL CHECK(length(exit)=19 AND datetime(exit) IS NOT NULL AND exit>=entry),
 cost_cents INTEGER NOT NULL CHECK(cost_cents>=0)
) STRICT;
CREATE TABLE IF NOT EXISTS payment (
 payment_id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES parking_session,
 amount_cents INTEGER NOT NULL CHECK(amount_cents>=0), method TEXT NOT NULL,
 paid_at TEXT NOT NULL CHECK(datetime(paid_at) IS NOT NULL)
) STRICT;
CREATE TABLE IF NOT EXISTS inspection_group (
 group_id TEXT PRIMARY KEY, name TEXT NOT NULL, capacity100 INTEGER NOT NULL CHECK(capacity100>0)
) STRICT;
CREATE TABLE IF NOT EXISTS employee (
 employee_id TEXT PRIMARY KEY, group_id TEXT NOT NULL REFERENCES inspection_group,
 name TEXT NOT NULL, position TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS task (
 task_id INTEGER PRIMARY KEY, date TEXT NOT NULL CHECK(length(date)=10 AND date(date) IS NOT NULL),
 zone_id TEXT NOT NULL REFERENCES zone, service_code TEXT NOT NULL REFERENCES work_type,
 group_id TEXT REFERENCES inspection_group, duration100 INTEGER NOT NULL CHECK(duration100>0),
 UNIQUE(date,zone_id,service_code)
) STRICT;
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY,value TEXT NOT NULL) STRICT;
CREATE INDEX IF NOT EXISTS session_zone_time ON parking_session(zone_id,entry);
CREATE INDEX IF NOT EXISTS task_group_day ON task(group_id,date);
CREATE TRIGGER IF NOT EXISTS task_capacity_insert BEFORE INSERT ON task
WHEN NEW.group_id IS NOT NULL AND NEW.duration100 + COALESCE(
 (SELECT SUM(duration100) FROM task WHERE date=NEW.date AND group_id=NEW.group_id),0
) > (SELECT capacity100 FROM inspection_group WHERE group_id=NEW.group_id)
BEGIN SELECT RAISE(ABORT,'group shift exceeded'); END;
CREATE TRIGGER IF NOT EXISTS task_capacity_update BEFORE UPDATE ON task
WHEN NEW.group_id IS NOT NULL AND NEW.duration100 + COALESCE(
 (SELECT SUM(duration100) FROM task WHERE date=NEW.date AND group_id=NEW.group_id AND task_id<>OLD.task_id),0
) > (SELECT capacity100 FROM inspection_group WHERE group_id=NEW.group_id)
BEGIN SELECT RAISE(ABORT,'group shift exceeded'); END;
CREATE TRIGGER IF NOT EXISTS group_capacity_update BEFORE UPDATE OF capacity100 ON inspection_group
WHEN NEW.capacity100 < COALESCE((SELECT MAX(load) FROM
 (SELECT SUM(duration100) AS load FROM task WHERE group_id=OLD.group_id GROUP BY date)),0)
BEGIN SELECT RAISE(ABORT,'capacity below existing load'); END;
CREATE VIEW IF NOT EXISTS zone_revenue AS
 SELECT z.zone_id,z.name,COUNT(s.session_id) AS sessions,COALESCE(SUM(s.cost_cents),0) AS revenue_cents
 FROM zone z LEFT JOIN parking_session s ON s.zone_id=z.zone_id GROUP BY z.zone_id;
CREATE VIEW IF NOT EXISTS daily_load AS
 SELECT date,group_id,SUM(duration100) AS load100 FROM task WHERE group_id IS NOT NULL GROUP BY date,group_id;
CREATE VIEW IF NOT EXISTS payment_difference AS
 SELECT s.session_id,s.cost_cents-COALESCE(SUM(p.amount_cents),0) AS unpaid_cents
 FROM parking_session s LEFT JOIN payment p ON p.session_id=s.session_id GROUP BY s.session_id;
