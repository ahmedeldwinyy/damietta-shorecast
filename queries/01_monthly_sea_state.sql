SELECT month,
       ROUND(AVG(wave_height), 2)                     AS mean_hs_m,
       ROUND(MIN(wave_height), 2)                     AS min_hs_m,
       ROUND(MAX(wave_height), 2)                     AS max_hs_m,
       ROUND(AVG(sea_surface_temperature), 1)         AS mean_sst_c,
       ROUND(AVG(wind_speed_ms), 1)                   AS mean_wind_ms,
       COUNT(*)                                       AS hours
FROM hourly
WHERE series = 'history' AND wave_height IS NOT NULL
GROUP BY month ORDER BY month;
