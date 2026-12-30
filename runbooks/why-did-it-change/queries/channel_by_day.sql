-- Visits each day for every channel, this week.
SELECT day, channel, SUM(visits) AS visits, SUM(signups) AS signups
FROM daily WHERE week_start=:week GROUP BY day, channel ORDER BY channel, day
