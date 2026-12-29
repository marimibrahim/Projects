SELECT race, driver, stint, compound, lap_number, lap_time_s,
AVG(lap_time_s) OVER (
    PARTITION BY race_id, driver, stint
    ORDER BY lap_number ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
) AS rolling_3_lap
FROM clean_laps
ORDER BY race, driver, lap_number;