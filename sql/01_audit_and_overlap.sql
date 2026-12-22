-- 01_audit_and_overlap.sql
-- Kiểm tra chất lượng dữ liệu gốc và xác minh ab_test.csv không liên kết khóa ngoại với reg_data/auth_data

WITH reg AS (
    SELECT
        CAST(uid AS BIGINT) AS uid,
        CAST(reg_ts AS BIGINT) AS reg_ts,
        CAST(to_timestamp(reg_ts) AT TIME ZONE 'UTC' AS DATE) AS reg_date
    FROM read_csv('reg_data.csv', delim = ';', header = true)
),
auth AS (
    SELECT
        CAST(uid AS BIGINT) AS uid,
        CAST(auth_ts AS BIGINT) AS auth_ts,
        CAST(to_timestamp(auth_ts) AT TIME ZONE 'UTC' AS DATE) AS auth_date
    FROM read_csv('auth_data.csv', delim = ';', header = true)
)
SELECT
    (SELECT COUNT(*) FROM reg) AS reg_rows,
    (SELECT COUNT(DISTINCT uid) FROM reg) AS reg_unique_uids,
    (SELECT COUNT(*) FROM auth) AS auth_rows,
    (SELECT COUNT(DISTINCT uid) FROM auth) AS auth_unique_uids,
    (SELECT COUNT(DISTINCT (uid, auth_date)) FROM auth) AS auth_unique_uid_dates,
    (SELECT MIN(reg_date) FROM reg) AS min_date_utc,
    (SELECT MAX(auth_date) FROM auth) AS max_date_utc,
    (SELECT COUNT(*) FROM auth a JOIN reg r USING (uid) WHERE a.auth_ts < r.reg_ts) AS auth_before_reg,
    (SELECT COUNT(*) FROM auth a LEFT JOIN reg r USING (uid) WHERE r.uid IS NULL) AS orphan_auth_uids;

-- Kiểm chứng phạm vi: ab_test.user_id trùng dải số nguyên 1..404.770 (~90% mật độ ID của reg_data)
-- nhưng không phải khóa ngoại cùng tập người chơi
WITH r AS (
    SELECT uid, CAST(to_timestamp(reg_ts) AT TIME ZONE 'UTC' AS DATE) AS reg_date
    FROM read_csv('reg_data.csv', delim = ';', header = true)
),
u_ret AS (
    SELECT
        r.uid,
        COUNT(*) AS total_logins,
        MAX(CASE WHEN CAST(to_timestamp(a.auth_ts) AT TIME ZONE 'UTC' AS DATE) - r.reg_date = 1 THEN 1 ELSE 0 END) AS d1,
        MAX(CASE WHEN CAST(to_timestamp(a.auth_ts) AT TIME ZONE 'UTC' AS DATE) - r.reg_date = 7 THEN 1 ELSE 0 END) AS d7
    FROM r
    JOIN read_csv('auth_data.csv', delim = ';', header = true) a USING (uid)
    GROUP BY r.uid
),
ab AS (
    SELECT CAST(user_id AS BIGINT) AS uid, CAST(revenue AS BIGINT) AS revenue, LOWER(TRIM(testgroup)) AS testgroup
    FROM read_csv('ab_test.csv', delim = ';', header = true)
)
SELECT
    ab.testgroup,
    COUNT(*) AS ab_users,
    COUNT(u.uid) AS id_overlap_count,
    ROUND(100.0 * COUNT(u.uid) / COUNT(*), 2) AS id_overlap_pct,
    ROUND(AVG(u.total_logins), 2) AS avg_logins,
    ROUND(AVG(u.d1) * 100, 3) AS d1_retention_pct,
    ROUND(AVG(u.d7) * 100, 3) AS d7_retention_pct
FROM ab
LEFT JOIN u_ret u USING (uid)
GROUP BY ab.testgroup
ORDER BY ab.testgroup;
