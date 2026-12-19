SELECT scientific_name, common_name_en, guild, depth_min_m, depth_max_m,
       spawning_months, egypt_fishbase, egypt_survey, shore_verdict
FROM species WHERE shore_reachable = 1
ORDER BY guild, scientific_name;
