-- 02_cohort_retention.sql
-- Tính Classic Retention (D0..D35), Rolling Retention và phân bố ngày quay lại đầu tiên
-- Mọi chỉ số đều lọc Maturity Window: chỉ tính cohort đã đủ N ngày tuổi tính tới ngày cuối cùng (2020-09-23)

WITH bounds AS (
    SELECT MAX(CAST(to_timestamp(auth_ts) AT TIME ZONE 'UTC' AS DATE)) AS max_date
    FROM read_csv('auth_data.csv', delim = ';', header = true)
),
reg AS (
    SELECT uid, CAST(to_timestamp(reg_ts) AT TIME ZONE 'UTC' AS DATE) AS reg_date
    FROM read_csv('reg_data.csv', delim = ';', header = true)
),
user_diffs AS (
    SELECT
        r.uid,
        r.reg_date,
        (CAST(to_timestamp(a.auth_ts) AT TIME ZONE 'UTC' AS DATE) - r.reg_date)::INT AS day_n
    FROM reg r
    JOIN read_csv('auth_data.csv', delim = ';', header = true) a USING (uid)
    WHERE (CAST(to_timestamp(a.auth_ts) AT TIME ZONE 'UTC' AS DATE) - r.reg_date) BETWEEN 0 AND 35
),
days AS (
    SELECT UNNEST(RANGE(0, 36)) AS day_n
)
SELECT
    d.day_n,
    (SELECT COUNT(*) FROM reg r CROSS JOIN bounds b WHERE r.reg_date <= b.max_date - d.day_n * INTERVAL 1 DAY) AS eligible_users,
    COUNT(DISTINCT ud.uid) AS retained_users,
    ROUND(
        100.0 * COUNT(DISTINCT ud.uid)
        / (SELECT COUNT(*) FROM reg r CROSS JOIN bounds b WHERE r.reg_date <= b.max_date - d.day_n * INTERVAL 1 DAY),
        3
    ) AS classic_retention_pct
FROM days d
CROSS JOIN bounds b
LEFT JOIN user_diffs ud
    ON ud.day_n = d.day_n
   AND ud.reg_date <= b.max_date - d.day_n * INTERVAL 1 DAY
GROUP BY d.day_n
ORDER BY d.day_n;

-- Kiểm tra độ ổn định Classic & Rolling Retention theo năm đăng ký (2013 - 2020)
WITH bounds AS (
    SELECT MAX(CAST(to_timestamp(auth_ts) AT TIME ZONE 'UTC' AS DATE)) AS max_date
    FROM read_csv('auth_data.csv', delim = ';', header = true)
),
reg AS (
    SELECT uid, CAST(to_timestamp(reg_ts) AT TIME ZONE 'UTC' AS DATE) AS reg_date
    FROM read_csv('reg_data.csv', delim = ';', header = true)
),
u AS (
    SELECT
        r.uid,
        r.reg_date,
        EXTRACT(YEAR FROM r.reg_date)::INT AS reg_year,
        MAX(CASE WHEN CAST(to_timestamp(a.auth_ts) AT TIME ZONE 'UTC' AS DATE) - r.reg_date = 1 THEN 1 ELSE 0 END) AS d1,
        MAX(CASE WHEN CAST(to_timestamp(a.auth_ts) AT TIME ZONE 'UTC' AS DATE) - r.reg_date = 7 THEN 1 ELSE 0 END) AS d7,
        MAX(CASE WHEN CAST(to_timestamp(a.auth_ts) AT TIME ZONE 'UTC' AS DATE) - r.reg_date = 30 THEN 1 ELSE 0 END) AS d30,
        MAX(CASE WHEN CAST(to_timestamp(a.auth_ts) AT TIME ZONE 'UTC' AS DATE) - r.reg_date >= 1 THEN 1 ELSE 0 END) AS r_d1,
        MAX(CASE WHEN CAST(to_timestamp(a.auth_ts) AT TIME ZONE 'UTC' AS DATE) - r.reg_date >= 7 THEN 1 ELSE 0 END) AS r_d7
    FROM reg r
    JOIN read_csv('auth_data.csv', delim = ';', header = true) a USING (uid)
    GROUP BY r.uid, r.reg_date
)
SELECT
    reg_year,
    COUNT(*) AS cohort_users,
    ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 1 DAY THEN d1 END) * 100, 2) AS classic_d1_pct,
    ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN d7 END) * 100, 2) AS classic_d7_pct,
    ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 30 DAY THEN d30 END) * 100, 2) AS classic_d30_pct,
    -- Lọc đủ 7 ngày tuổi cho Rolling D1+ để tránh right-censoring (do ngày quay lại đầu tiên có thể tới D7)
    ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN r_d1 END) * 100, 2) AS rolling_d1_pct,
    ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN r_d7 END) * 100, 2) AS rolling_d7_pct
FROM u
CROSS JOIN bounds b
WHERE reg_year >= 2013
GROUP BY reg_year
ORDER BY reg_year;
