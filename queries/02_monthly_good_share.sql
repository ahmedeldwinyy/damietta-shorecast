SELECT month,
       ROUND(100.0 * SUM(CASE WHEN score_base >= :good_cut AND unsafe = 0 THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_good_plus,
       ROUND(100.0 * SUM(unsafe) / COUNT(*), 1)                                                             AS pct_gated,
       ROUND(AVG(score_base), 1)                                                                             AS mean_score
FROM hourly WHERE series = 'history'
GROUP BY month ORDER BY month;
