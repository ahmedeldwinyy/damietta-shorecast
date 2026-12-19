SELECT 'history' AS series, COUNT(*) AS rows,
       SUM(CASE WHEN wave_height IS NOT NULL THEN 1 ELSE 0 END)          AS with_waves,
       SUM(CASE WHEN sea_surface_temperature IS NOT NULL THEN 1 ELSE 0 END) AS with_sst,
       SUM(CASE WHEN tide_range_12h_m IS NOT NULL THEN 1 ELSE 0 END)     AS with_tide
FROM hourly WHERE series='history'
UNION ALL
SELECT 'forecast', COUNT(*),
       SUM(CASE WHEN wave_height IS NOT NULL THEN 1 ELSE 0 END),
       SUM(CASE WHEN sea_surface_temperature IS NOT NULL THEN 1 ELSE 0 END),
       SUM(CASE WHEN tide_range_12h_m IS NOT NULL THEN 1 ELSE 0 END)
FROM hourly WHERE series='forecast';
