CREATE TABLE races (
    race_id SERIAL PRIMARY KEY,
    season INT NOT NULL,
    name TEXT NOT NULL,
    total_laps INT NOT NULL,
    UNIQUE (season, name)
);

CREATE TABLE laps (
    race_id INT REFERENCES races ON DELETE CASCADE,
    driver TEXT,
    team TEXT,
    lap_number INT,
    stint INT,
    compound TEXT,
    tyre_age INT,
    lap_time_s DOUBLE PRECISION,
    track_status TEXT,
    is_accurate BOOLEAN,
    pit_lap BOOLEAN,
    PRIMARY KEY (race_id, driver, lap_number)
);

CREATE TABLE telemetry (
    race_id INT,
    driver TEXT,
    lap_number INT,
    sample INT,
    distance_m REAL,
    speed_kmh REAL,
    throttle REAL,
    brake BOOLEAN,
    drs_open BOOLEAN, 
    PRIMARY KEY (race_id, driver, lap_number, sample),
    FOREIGN KEY (race_id, driver, lap_number) REFERENCES laps ON DELETE CASCADE
);
