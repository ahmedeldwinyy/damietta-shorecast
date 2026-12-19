SELECT CASE
         WHEN wind_shore_angle_deg < 22.5 OR wind_shore_angle_deg >= 337.5 THEN 'onshore (off the sea)'
         WHEN wind_shore_angle_deg BETWEEN 22.5 AND 67.5 THEN 'onshore-quarter'
         WHEN wind_shore_angle_deg BETWEEN 67.5 AND 112.5 THEN 'alongshore'
         WHEN wind_shore_angle_deg BETWEEN 112.5 AND 157.5 THEN 'offshore-quarter'
         ELSE 'offshore (off the land)'
       END AS sector,
       COUNT(*) AS hours,
       ROUND(AVG(wind_speed_ms), 1) AS mean_wind_ms,
       ROUND(AVG(wave_height), 2)   AS mean_hs_m
FROM hourly WHERE series = 'history' AND wind_shore_angle_deg IS NOT NULL
GROUP BY sector ORDER BY hours DESC;
