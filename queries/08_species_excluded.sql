SELECT scientific_name, common_name_en, guild, depth_min_m, depth_max_m, shore_verdict, conflict
FROM species WHERE shore_reachable = 0
ORDER BY depth_min_m DESC;
