SELECT band_base AS band, COUNT(*) AS hours,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM hourly WHERE series='history'), 1) AS pct
FROM hourly WHERE series = 'history'
GROUP BY band_base ORDER BY hours DESC;
