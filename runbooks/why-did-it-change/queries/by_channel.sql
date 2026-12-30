-- Sign-ups by channel, this week against the week before.
SELECT channel,
  SUM(CASE WHEN week_start=:prev THEN signups END) AS signups_before,
  SUM(CASE WHEN week_start=:week THEN signups END) AS signups_now,
  SUM(CASE WHEN week_start=:week THEN signups ELSE -signups END) AS change,
  ROUND(100.0*SUM(CASE WHEN week_start=:week THEN signups ELSE -signups END)
    /SUM(CASE WHEN week_start=:prev THEN signups END),1) AS change_pct,
  ROUND(100.0*SUM(CASE WHEN week_start=:week THEN visits ELSE -visits END)
    /SUM(CASE WHEN week_start=:prev THEN visits END),1) AS visits_change_pct
FROM daily WHERE week_start IN (:week,:prev) GROUP BY channel ORDER BY change
