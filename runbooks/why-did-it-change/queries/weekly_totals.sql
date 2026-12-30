-- Sign-ups, visits and conversion for every week we have.
SELECT week_start, SUM(visits) AS visits, SUM(signups) AS signups,
       ROUND(100.0*SUM(signups)/SUM(visits),2) AS conversion_pct
FROM daily GROUP BY week_start ORDER BY week_start
