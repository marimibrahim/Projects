CREATE OR REPLACE VIEW clean_laps AS
WITH med AS (
    SELECT race_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY lap_time_s) AS median_s
    FROM laps
    GROUP BY race_id
)

SELECT l.*, r.name AS race, r.total_laps
FROM laps l
JOIN races r USING (race_id)
JOIN med m USING (race_id)
WHERE l.track_status = '1'
AND l.is_accurate
AND NOT l.pit_lap
AND l.lap_number > 1
AND l.compound IN ('SOFT', 'MEDIUM', 'HARD')
AND l.tyre_age IS NOT NULL
AND l.lap_time_s < m.median_s * 1.07;