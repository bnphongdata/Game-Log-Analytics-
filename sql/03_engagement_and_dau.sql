-- 03_engagement_and_dau.sql
-- Phân tích tần suất đăng nhập, mức độ tập trung lưu lượng và DAU/MAU Stickiness theo tháng

-- 1. Phân nhóm mức độ gắn kết theo tổng số ngày đăng nhập
WITH user_stats AS (
    SELECT
        uid,
        COUNT(*) AS login_days,
        (MAX(auth_ts) - MIN(auth_ts)) / 86400.0 AS lifespan_days
    FROM read_csv('auth_data.csv', delim = ';', header = true)
    GROUP BY uid
)
SELECT
    CASE
        WHEN login_days = 1 THEN '1_day_only'
        WHEN login_days BETWEEN 2 AND 9 THEN '2_to_9_casual'
        WHEN login_days BETWEEN 10 AND 99 THEN '10_to_99_core'
        ELSE '100_plus_power'
    END AS engagement_tier,
    COUNT(*) AS users,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS user_share_pct,
    SUM(login_days) AS total_logins,
    ROUND(100.0 * SUM(login_days) / SUM(SUM(login_days)) OVER (), 2) AS login_share_pct,
    ROUND(AVG(login_days), 1) AS avg_logins,
    ROUND(MEDIAN(lifespan_days), 1) AS median_lifespan_days
FROM user_stats
GROUP BY engagement_tier
ORDER BY engagement_tier;

-- 2. Xu hướng DAU, MAU, Stickiness và đăng ký mới theo tháng (2019-01 đến 2020-09)
-- Lưu ý: Tháng 2020-09 chỉ có 23 ngày (đến 2020-09-23), cần đánh dấu kỳ chưa đủ tháng
WITH auth AS (
    SELECT
        uid,
        CAST(to_timestamp(auth_ts) AT TIME ZONE 'UTC' AS DATE) AS auth_date,
        STRFTIME(to_timestamp(auth_ts) AT TIME ZONE 'UTC', '%Y-%m') AS ym
    FROM read_csv('auth_data.csv', delim = ';', header = true)
    WHERE CAST(to_timestamp(auth_ts) AT TIME ZONE 'UTC' AS DATE) >= DATE '2019-01-01'
),
daily AS (
    SELECT ym, auth_date, COUNT(DISTINCT uid) AS dau
    FROM auth
    GROUP BY ym, auth_date
),
mau AS (
    SELECT ym, COUNT(DISTINCT uid) AS mau, COUNT(*) AS monthly_logins
    FROM auth
    GROUP BY ym
),
regs AS (
    SELECT
        STRFTIME(to_timestamp(reg_ts) AT TIME ZONE 'UTC', '%Y-%m') AS ym,
        COUNT(*) AS new_regs
    FROM read_csv('reg_data.csv', delim = ';', header = true)
    WHERE CAST(to_timestamp(reg_ts) AT TIME ZONE 'UTC' AS DATE) >= DATE '2019-01-01'
    GROUP BY ym
)
SELECT
    m.ym,
    COUNT(d.auth_date) AS days_observed,
    COALESCE(r.new_regs, 0) AS new_regs,
    ROUND(AVG(d.dau), 0) AS avg_dau,
    m.mau,
    ROUND(AVG(d.dau) * 100.0 / m.mau, 2) AS stickiness_pct,
    m.monthly_logins
FROM mau m
JOIN daily d USING (ym)
LEFT JOIN regs r USING (ym)
GROUP BY m.ym, r.new_regs, m.mau, m.monthly_logins
ORDER BY m.ym;
