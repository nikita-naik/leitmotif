-- Sign-ups each day, beside the same weekday a week earlier.
SELECT a.day, a.signups AS signups_now, b.signups AS signups_before,
       ROUND(100.0*(a.signups-b.signups)/b.signups,1) AS change_pct
FROM (SELECT day, SUM(signups) signups FROM daily WHERE week_start=:week GROUP BY day) a
JOIN (SELECT day, SUM(signups) signups FROM daily WHERE week_start=:prev GROUP BY day) b
  ON b.day=date(a.day,'-7 day') ORDER BY a.day
