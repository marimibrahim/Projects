SELECT r.name, t.driver,
ROUND(100.0 * AVG(t.drs_open::int), 1) AS pct_samples_drs_open,
MAX(t.speed_kmh) FILTER (WHERE t.drs_open) AS top_speed_open,
MAX(t.speed_kmh) FILTER (WHERE NOT t.drs_open) AS top_speed_closed
FROM telemetry t
JOIN races r USING (race_id)
GROUP BY r.name, t.driver
ORDER BY r.name, pct_samples_drs_open DESC;