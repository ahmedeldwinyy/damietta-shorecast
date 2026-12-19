SELECT start_local, end_local, hours, mean_score, max_score,
       mean_wave_height_m, max_gust_kmh, mean_sst_c, dominant_wind
FROM windows ORDER BY mean_score DESC, hours DESC;
