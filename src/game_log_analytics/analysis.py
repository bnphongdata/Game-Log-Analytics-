"""Pipeline DuckDB phân tích Retention, mức độ gắn kết và DAU/MAU trên 1 triệu người chơi."""

from __future__ import annotations

import json
from math import erfc, sqrt
from pathlib import Path
from typing import Any

import duckdb


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Khoảng tin cậy Wilson 95% (tỷ lệ %) cho một chỉ số chuyển đổi/giữ chân."""
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half) * 100.0, min(1.0, center + half) * 100.0)


def two_proportion_ztest(k1: int, n1: int, k2: int, n2: int) -> dict[str, float]:
    """Kiểm định hai tỷ lệ (two-proportion z-test, hai phía) cho nhóm A vs B."""
    if n1 <= 0 or n2 <= 0:
        return {"z_stat": 0.0, "p_value": 1.0, "diff_pp": 0.0}
    p1 = k1 / n1
    p2 = k2 / n2
    pooled = (k1 + k2) / (n1 + n2)
    se = sqrt(pooled * (1.0 - pooled) * (1.0 / n1 + 1.0 / n2))
    if se == 0.0:
        return {"z_stat": 0.0, "p_value": 1.0, "diff_pp": round((p1 - p2) * 100.0, 4)}
    z = (p1 - p2) / se
    p_val = erfc(abs(z) / sqrt(2.0))
    return {"z_stat": round(z, 4), "p_value": round(p_val, 4), "diff_pp": round((p1 - p2) * 100.0, 4)}


def _df_to_records(df: Any) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        clean: dict[str, Any] = {}
        for k, v in row.items():
            if hasattr(v, "item"):
                clean[k] = v.item()
            elif hasattr(v, "isoformat"):
                clean[k] = v.isoformat()
            else:
                clean[k] = v
        records.append(clean)
    return records


def run_analysis(data_dir: Path, outputs_dir: Path) -> dict[str, Any]:
    """Chạy toàn bộ truy vấn DuckDB trên reg_data.csv, auth_data.csv và kiểm tra ab_test.csv."""
    outputs_dir.mkdir(parents=True, exist_ok=True)

    reg_csv = (data_dir / "reg_data.csv").resolve().as_posix()
    auth_csv = (data_dir / "auth_data.csv").resolve().as_posix()
    ab_csv = (data_dir / "ab_test.csv").resolve().as_posix()

    con = duckdb.connect(database=":memory:")
    con.execute(
        f"""
        CREATE TEMP TABLE reg AS
        SELECT
            CAST(uid AS BIGINT) AS uid,
            CAST(reg_ts AS BIGINT) AS reg_ts,
            CAST(to_timestamp(reg_ts) AT TIME ZONE 'UTC' AS DATE) AS reg_date
        FROM read_csv('{reg_csv}', delim = ';', header = true);

        CREATE TEMP TABLE auth AS
        SELECT
            CAST(uid AS BIGINT) AS uid,
            CAST(auth_ts AS BIGINT) AS auth_ts,
            CAST(to_timestamp(auth_ts) AT TIME ZONE 'UTC' AS DATE) AS auth_date
        FROM read_csv('{auth_csv}', delim = ';', header = true);

        CREATE TEMP TABLE user_activity AS
        SELECT
            r.uid,
            r.reg_ts,
            r.reg_date,
            EXTRACT(YEAR FROM r.reg_date)::INT AS reg_year,
            COUNT(*) AS logins,
            (MAX(a.auth_ts) - r.reg_ts) / 86400.0 AS lifespan_days,
            MAX((a.auth_date - r.reg_date)::INT) AS max_day,
            MIN(CASE WHEN a.auth_date > r.reg_date THEN (a.auth_date - r.reg_date)::INT END) AS first_ret_day,
            MAX(CASE WHEN a.auth_date - r.reg_date = 1 THEN 1 ELSE 0 END) AS d1,
            MAX(CASE WHEN a.auth_date - r.reg_date = 3 THEN 1 ELSE 0 END) AS d3,
            MAX(CASE WHEN a.auth_date - r.reg_date = 6 THEN 1 ELSE 0 END) AS d6,
            MAX(CASE WHEN a.auth_date - r.reg_date = 7 THEN 1 ELSE 0 END) AS d7,
            MAX(CASE WHEN a.auth_date - r.reg_date = 14 THEN 1 ELSE 0 END) AS d14,
            MAX(CASE WHEN a.auth_date - r.reg_date = 30 THEN 1 ELSE 0 END) AS d30
        FROM reg r
        JOIN auth a USING (uid)
        GROUP BY r.uid, r.reg_ts, r.reg_date;
        """
    )

    # 1. Data Audit
    audit_row = con.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM reg) AS reg_rows,
            (SELECT COUNT(DISTINCT uid) FROM reg) AS reg_unique_uids,
            (SELECT MIN(uid) FROM reg) AS min_uid,
            (SELECT MAX(uid) FROM reg) AS max_uid,
            (SELECT MIN(reg_date) FROM reg) AS min_date_utc,
            (SELECT MAX(auth_date) FROM auth) AS max_date_utc,
            (SELECT COUNT(*) FROM auth) AS auth_rows,
            (SELECT COUNT(DISTINCT uid) FROM auth) AS auth_unique_uids,
            (SELECT COUNT(DISTINCT (uid, auth_date)) FROM auth) AS auth_unique_uid_dates,
            (SELECT COUNT(*) FROM auth a JOIN reg r USING (uid) WHERE a.auth_ts < r.reg_ts) AS auth_before_reg,
            (SELECT COUNT(*) FROM auth a JOIN reg r USING (uid) WHERE a.auth_ts = r.reg_ts) AS auth_exact_eq_reg,
            (SELECT COUNT(*) FROM auth a LEFT JOIN reg r USING (uid) WHERE r.uid IS NULL) AS orphan_auth_uids
        """
    ).fetchone()
    data_audit = {
        "reg_rows": int(audit_row[0]),
        "reg_unique_uids": int(audit_row[1]),
        "min_uid": int(audit_row[2]),
        "max_uid": int(audit_row[3]),
        "min_date_utc": audit_row[4].isoformat(),
        "max_date_utc": audit_row[5].isoformat(),
        "auth_rows": int(audit_row[6]),
        "auth_unique_uids": int(audit_row[7]),
        "auth_unique_uid_dates": int(audit_row[8]),
        "auth_before_reg": int(audit_row[9]),
        "auth_exact_eq_reg": int(audit_row[10]),
        "orphan_auth_uids": int(audit_row[11]),
    }

    # 2. Scope Check: ab_test.csv vs reg_data/auth_data (Anti-False-Join proof + z-test + maturity window)
    ab_overlap_df = con.execute(
        f"""
        WITH max_b AS (SELECT MAX(auth_date) AS max_date FROM auth),
        ab AS (
            SELECT
                CAST(user_id AS BIGINT) AS uid,
                CAST(revenue AS BIGINT) AS revenue,
                LOWER(TRIM(CAST(testgroup AS VARCHAR))) AS testgroup
            FROM read_csv('{ab_csv}', delim = ';', header = true)
        )
        SELECT
            ab.testgroup,
            COUNT(*) AS ab_users,
            COUNT(u.uid) AS id_overlap_count,
            ROUND(100.0 * COUNT(u.uid) / COUNT(*), 2) AS id_overlap_pct,
            MIN(u.reg_year) AS min_overlap_reg_year,
            MAX(u.reg_year) AS max_overlap_reg_year,
            ROUND(AVG(u.logins), 2) AS avg_logins,
            SUM(CASE WHEN u.uid IS NOT NULL AND u.reg_date <= b.max_date - INTERVAL 1 DAY THEN 1 ELSE 0 END) AS d1_eligible,
            SUM(CASE WHEN u.uid IS NOT NULL AND u.reg_date <= b.max_date - INTERVAL 1 DAY THEN u.d1 ELSE 0 END) AS d1_retained,
            ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 1 DAY THEN u.d1 END) * 100.0, 3) AS d1_pct,
            SUM(CASE WHEN u.uid IS NOT NULL AND u.reg_date <= b.max_date - INTERVAL 7 DAY THEN 1 ELSE 0 END) AS d7_eligible,
            SUM(CASE WHEN u.uid IS NOT NULL AND u.reg_date <= b.max_date - INTERVAL 7 DAY THEN u.d7 ELSE 0 END) AS d7_retained,
            ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN u.d7 END) * 100.0, 3) AS d7_pct
        FROM ab
        LEFT JOIN user_activity u USING (uid)
        CROSS JOIN max_b b
        GROUP BY ab.testgroup
        ORDER BY ab.testgroup
        """
    ).fetchdf()
    ab_records = _df_to_records(ab_overlap_df)
    ab_tests: dict[str, Any] = {}
    if len(ab_records) == 2:
        ga, gb = ab_records[0], ab_records[1]
        ab_tests = {
            "d1_a_vs_b": two_proportion_ztest(
                int(ga["d1_retained"]), int(ga["d1_eligible"]), int(gb["d1_retained"]), int(gb["d1_eligible"])
            ),
            "d7_a_vs_b": two_proportion_ztest(
                int(ga["d7_retained"]), int(ga["d7_eligible"]), int(gb["d7_retained"]), int(gb["d7_eligible"])
            ),
        }
    ab_total = con.execute(
        f"""
        WITH ab AS (SELECT CAST(user_id AS BIGINT) AS uid FROM read_csv('{ab_csv}', delim = ';', header = true))
        SELECT
            COUNT(*) AS ab_rows,
            SUM(CASE WHEN u.uid IS NOT NULL THEN 1 ELSE 0 END) AS matched_uids,
            SUM(CASE WHEN u.uid IS NULL THEN 1 ELSE 0 END) AS unmatched_uids
        FROM ab LEFT JOIN user_activity u USING (uid)
        """
    ).fetchone()
    ab_scope_check = {
        "ab_rows": int(ab_total[0]),
        "matched_uids": int(ab_total[1]),
        "unmatched_uids": int(ab_total[2]),
        "matched_pct": round(float(ab_total[1]) / float(ab_total[0]) * 100.0, 2),
        "by_group": ab_records,
        "proportion_tests": ab_tests,
    }

    # 3. Maturity-Windowed Classic & Rolling Retention (D0..D35)
    curve_df = con.execute(
        """
        WITH max_b AS (SELECT MAX(auth_date) AS max_date FROM auth),
             diffs AS (
                 SELECT
                     r.uid,
                     r.reg_date,
                     (a.auth_date - r.reg_date)::INT AS day_n
                 FROM reg r
                 JOIN auth a USING (uid)
                 WHERE (a.auth_date - r.reg_date) BETWEEN 0 AND 35
             ),
             days AS (SELECT UNNEST(RANGE(0, 36)) AS day_n)
        SELECT
            d.day_n,
            (SELECT COUNT(*) FROM reg r CROSS JOIN max_b b WHERE r.reg_date <= b.max_date - d.day_n * INTERVAL 1 DAY) AS eligible_users,
            COUNT(DISTINCT CASE WHEN df.reg_date <= b.max_date - d.day_n * INTERVAL 1 DAY THEN df.uid END) AS retained_users
        FROM days d
        CROSS JOIN max_b b
        LEFT JOIN diffs df ON df.day_n = d.day_n
        GROUP BY d.day_n
        ORDER BY d.day_n
        """
    ).fetchdf()
    rolling_df = con.execute(
        """
        WITH max_b AS (SELECT MAX(auth_date) AS max_date FROM auth),
             days AS (SELECT UNNEST([1, 3, 6, 7, 14, 30]) AS day_n)
        SELECT
            d.day_n,
            -- Rolling retention can have first return up to D7, so enforce at least 7-day maturity
            SUM(CASE WHEN u.reg_date <= b.max_date - GREATEST(d.day_n, 7) * INTERVAL 1 DAY THEN 1 ELSE 0 END) AS eligible_users,
            SUM(CASE WHEN u.reg_date <= b.max_date - GREATEST(d.day_n, 7) * INTERVAL 1 DAY AND u.max_day >= d.day_n THEN 1 ELSE 0 END) AS rolling_users
        FROM days d
        CROSS JOIN max_b b
        CROSS JOIN user_activity u
        GROUP BY d.day_n
        ORDER BY d.day_n
        """
    ).fetchdf()
    rolling_map = {int(r["day_n"]): r for r in rolling_df.to_dict(orient="records")}

    retention_curve: list[dict[str, Any]] = []
    classic_milestones: dict[str, Any] = {}
    rolling_milestones: dict[str, Any] = {}
    for row in curve_df.to_dict(orient="records"):
        day_n = int(row["day_n"])
        elig = int(row["eligible_users"])
        ret = int(row["retained_users"])
        pct = ret / elig * 100.0 if elig > 0 else 0.0
        ci_low, ci_high = wilson_ci(ret, elig)
        item = {
            "day_n": day_n,
            "eligible_users": elig,
            "retained_users": ret,
            "classic_retention_pct": pct,
            "ci_low_pct": ci_low,
            "ci_high_pct": ci_high,
        }
        retention_curve.append(item)
        if day_n in {1, 3, 6, 7, 14, 30}:
            classic_milestones[f"d{day_n}"] = item
            r_row = rolling_map[day_n]
            r_elig = int(r_row["eligible_users"])
            r_cnt = int(r_row["rolling_users"])
            r_ci_l, r_ci_h = wilson_ci(r_cnt, r_elig)
            rolling_milestones[f"d{day_n}"] = {
                "day_n": day_n,
                "eligible_users": r_elig,
                "rolling_users": r_cnt,
                "rolling_retention_pct": r_cnt / r_elig * 100.0,
                "ci_low_pct": r_ci_l,
                "ci_high_pct": r_ci_h,
            }

    # 4. First Return Day Distribution (D1..D7)
    first_ret_summary = con.execute(
        """
        SELECT
            COUNT(*) AS returning_users,
            ROUND(AVG(first_ret_day), 2) AS mean_first_ret_day,
            QUANTILE_CONT(first_ret_day, 0.25) AS p25_first_ret_day,
            QUANTILE_CONT(first_ret_day, 0.50) AS median_first_ret_day,
            QUANTILE_CONT(first_ret_day, 0.75) AS p75_first_ret_day,
            MAX(first_ret_day) AS max_first_ret_day,
            SUM(CASE WHEN first_ret_day = 1 THEN 1 ELSE 0 END) AS first_ret_d1,
            SUM(CASE WHEN first_ret_day BETWEEN 2 AND 7 THEN 1 ELSE 0 END) AS first_ret_d2_7,
            SUM(CASE WHEN first_ret_day > 7 THEN 1 ELSE 0 END) AS first_ret_after_d7
        FROM user_activity
        WHERE first_ret_day IS NOT NULL
        """
    ).fetchone()
    first_ret_hist_df = con.execute(
        """
        SELECT
            first_ret_day::INT AS day_n,
            COUNT(*) AS users,
            ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM user_activity WHERE first_ret_day IS NOT NULL), 2) AS share_of_returning_pct,
            ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM user_activity), 3) AS share_of_total_pct
        FROM user_activity
        WHERE first_ret_day IS NOT NULL
        GROUP BY first_ret_day
        ORDER BY first_ret_day
        """
    ).fetchdf()

    # 5. Engagement Tiers & Login Distribution / Concentration & Inter-login Gap
    gap_row = con.execute(
        """
        WITH gaps AS (
            SELECT
                (auth_ts - LAG(auth_ts) OVER (PARTITION BY uid ORDER BY auth_ts)) / 86400.0 AS gap_days
            FROM auth
        )
        SELECT
            ROUND(AVG(gap_days), 2) AS avg_gap_days,
            ROUND(MEDIAN(gap_days), 2) AS med_gap_days
        FROM gaps
        WHERE gap_days IS NOT NULL
        """
    ).fetchone()
    dist_row = con.execute(
        """
        SELECT
            COUNT(*) AS total_users,
            SUM(CASE WHEN logins = 1 THEN 1 ELSE 0 END) AS single_login_users,
            SUM(CASE WHEN logins >= 2 THEN 1 ELSE 0 END) AS returning_users,
            ROUND(AVG(logins), 2) AS mean_logins,
            ROUND(STDDEV_SAMP(logins), 2) AS std_logins,
            QUANTILE_CONT(logins, 0.50) AS median_logins,
            QUANTILE_CONT(logins, 0.75) AS p75_logins,
            QUANTILE_CONT(logins, 0.90) AS p90_logins,
            QUANTILE_CONT(logins, 0.99) AS p99_logins,
            MAX(logins) AS max_logins
        FROM user_activity
        """
    ).fetchone()
    conc_row = con.execute(
        """
        WITH ranked AS (
            SELECT logins, NTILE(100) OVER (ORDER BY logins DESC) AS pct_bucket
            FROM user_activity
        )
        SELECT
            SUM(logins) AS total_logins,
            SUM(CASE WHEN pct_bucket = 1 THEN logins ELSE 0 END) AS top1_logins,
            SUM(CASE WHEN pct_bucket <= 5 THEN logins ELSE 0 END) AS top5_logins,
            SUM(CASE WHEN pct_bucket <= 10 THEN logins ELSE 0 END) AS top10_logins
        FROM ranked
        """
    ).fetchone()
    tiers_df = con.execute(
        """
        SELECT
            CASE
                WHEN logins = 1 THEN '1_day_only'
                WHEN logins BETWEEN 2 AND 9 THEN '2_to_9_casual'
                WHEN logins BETWEEN 10 AND 99 THEN '10_to_99_core'
                ELSE '100_plus_power'
            END AS engagement_tier,
            COUNT(*) AS users,
            100.0 * COUNT(*) / SUM(COUNT(*)) OVER () AS user_share_pct,
            SUM(logins) AS total_logins,
            100.0 * SUM(logins) / SUM(SUM(logins)) OVER () AS login_share_pct,
            ROUND(AVG(logins), 1) AS avg_logins,
            ROUND(MEDIAN(lifespan_days), 1) AS median_lifespan_days
        FROM user_activity
        GROUP BY engagement_tier
        ORDER BY engagement_tier
        """
    ).fetchdf()

    # 6. Yearly Retention Stability (2013 - 2020) & Weekday vs Weekend (2018 - 2020)
    yearly_df = con.execute(
        """
        WITH max_b AS (SELECT MAX(auth_date) AS max_date FROM auth)
        SELECT
            u.reg_year,
            COUNT(*)::BIGINT AS cohort_users,
            SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 1 DAY THEN 1 ELSE 0 END)::BIGINT AS classic_d1_eligible,
            SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 1 DAY THEN u.d1 ELSE 0 END)::BIGINT AS classic_d1_retained,
            SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN 1 ELSE 0 END)::BIGINT AS classic_d7_eligible,
            SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN u.d7 ELSE 0 END)::BIGINT AS classic_d7_retained,
            -- Enforce 7-day maturity for Rolling D1+ to prevent right-censoring on users registered 2020-09-17..22
            SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN 1 ELSE 0 END)::BIGINT AS rolling_d1_eligible,
            SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY AND u.max_day >= 1 THEN 1 ELSE 0 END)::BIGINT AS rolling_d1_retained,
            ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 1 DAY THEN u.d1 END) * 100.0, 2) AS classic_d1_pct,
            ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN u.d7 END) * 100.0, 2) AS classic_d7_pct,
            ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 30 DAY THEN u.d30 END) * 100.0, 2) AS classic_d30_pct,
            ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN CASE WHEN u.max_day >= 1 THEN 1.0 ELSE 0.0 END END) * 100.0, 2) AS rolling_d1_pct,
            ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN CASE WHEN u.max_day >= 7 THEN 1.0 ELSE 0.0 END END) * 100.0, 2) AS rolling_d7_pct
        FROM user_activity u
        CROSS JOIN max_b b
        WHERE u.reg_year >= 2013
        GROUP BY u.reg_year
        ORDER BY u.reg_year
        """
    ).fetchdf()
    weekday_df = con.execute(
        """
        WITH max_b AS (SELECT MAX(auth_date) AS max_date FROM auth)
        SELECT
            CASE WHEN ISODOW(u.reg_date) IN (6, 7) THEN 'Weekend' ELSE 'Weekday' END AS day_type,
            COUNT(*) AS users,
            ROUND(AVG(u.d1) * 100.0, 3) AS classic_d1_pct,
            ROUND(AVG(u.d7) * 100.0, 3) AS classic_d7_pct,
            ROUND(AVG(CASE WHEN u.max_day >= 1 THEN 1.0 ELSE 0.0 END) * 100.0, 3) AS rolling_d1_pct
        FROM user_activity u
        CROSS JOIN max_b b
        WHERE u.reg_date BETWEEN DATE '2018-01-01' AND b.max_date - INTERVAL 7 DAY
        GROUP BY day_type
        ORDER BY day_type
        """
    ).fetchdf()

    # 7. Monthly DAU / MAU / Stickiness, Registrations & Monthly Cohort Retention (2019-01 .. 2020-09)
    monthly_df = con.execute(
        """
        WITH max_b AS (SELECT MAX(auth_date) AS max_date FROM auth),
        a_sub AS (
            SELECT
                uid,
                auth_date,
                STRFTIME(auth_date, '%Y-%m') AS ym
            FROM auth
            WHERE auth_date >= DATE '2019-01-01'
        ),
        daily AS (
            SELECT ym, auth_date, COUNT(DISTINCT uid) AS dau
            FROM a_sub
            GROUP BY ym, auth_date
        ),
        mau AS (
            SELECT ym, COUNT(DISTINCT uid) AS mau, COUNT(*) AS monthly_logins
            FROM a_sub
            GROUP BY ym
        ),
        cohort_m AS (
            SELECT
                STRFTIME(u.reg_date, '%Y-%m') AS ym,
                COUNT(*)::BIGINT AS new_regs,
                SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN 1 ELSE 0 END)::BIGINT AS d7_eligible_users,
                SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN u.d7 ELSE 0 END)::BIGINT AS d7_retained_users,
                SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN 1 ELSE 0 END)::BIGINT AS rd1_eligible_users,
                SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY AND u.max_day >= 1 THEN 1 ELSE 0 END)::BIGINT AS rd1_retained_users,
                ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 1 DAY THEN u.d1 END) * 100.0, 2) AS cohort_d1_pct,
                ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN u.d7 END) * 100.0, 2) AS cohort_d7_pct,
                -- Enforce 7-day maturity window for Rolling D1+ to avoid right-censoring in 2020-09
                ROUND(AVG(CASE WHEN u.reg_date <= b.max_date - INTERVAL 7 DAY THEN CASE WHEN u.max_day >= 1 THEN 1.0 ELSE 0.0 END END) * 100.0, 2) AS cohort_rolling_d1_pct
            FROM user_activity u
            CROSS JOIN max_b b
            WHERE u.reg_date >= DATE '2019-01-01'
            GROUP BY STRFTIME(u.reg_date, '%Y-%m')
        )
        SELECT
            m.ym,
            EXTRACT(YEAR FROM STRPTIME(m.ym || '-01', '%Y-%m-%d'))::INT AS year_num,
            COUNT(d.auth_date)::INT AS days_observed,
            (
                COUNT(d.auth_date)
                < EXTRACT(DAY FROM (STRPTIME(m.ym || '-01', '%Y-%m-%d') + INTERVAL 1 MONTH - INTERVAL 1 DAY))
            ) AS is_partial_month,
            COALESCE(c.new_regs, 0)::BIGINT AS new_regs,
            ROUND(AVG(d.dau), 1) AS avg_dau,
            MAX(d.dau)::BIGINT AS max_dau,
            m.mau::BIGINT AS mau,
            ROUND(AVG(d.dau) * 100.0 / m.mau, 2) AS stickiness_pct,
            m.monthly_logins::BIGINT AS monthly_logins,
            COALESCE(c.d7_eligible_users, 0)::BIGINT AS d7_eligible_users,
            COALESCE(c.d7_retained_users, 0)::BIGINT AS d7_retained_users,
            COALESCE(c.rd1_eligible_users, 0)::BIGINT AS rd1_eligible_users,
            COALESCE(c.rd1_retained_users, 0)::BIGINT AS rd1_retained_users,
            c.cohort_d1_pct,
            c.cohort_d7_pct,
            c.cohort_rolling_d1_pct
        FROM mau m
        JOIN daily d USING (ym)
        LEFT JOIN cohort_m c USING (ym)
        GROUP BY m.ym, year_num, c.new_regs, m.mau, m.monthly_logins, c.d7_eligible_users, c.d7_retained_users, c.rd1_eligible_users, c.rd1_retained_users, c.cohort_d1_pct, c.cohort_d7_pct, c.cohort_rolling_d1_pct
        ORDER BY m.ym
        """
    ).fetchdf()

    con.close()

    total_users = int(dist_row[0])
    single_users = int(dist_row[1])
    ret_users = int(dist_row[2])
    total_logins = int(conc_row[0])

    summary: dict[str, Any] = {
        "data_audit": data_audit,
        "ab_scope_check": ab_scope_check,
        "retention": {
            "classic_milestones": classic_milestones,
            "rolling_milestones": rolling_milestones,
            "curve_d0_to_d35": retention_curve,
        },
        "first_return": {
            "returning_users": int(first_ret_summary[0]),
            "returning_pct_of_total": round(int(first_ret_summary[0]) / total_users * 100.0, 2),
            "mean_day": float(first_ret_summary[1]),
            "p25_day": float(first_ret_summary[2]),
            "median_day": float(first_ret_summary[3]),
            "p75_day": float(first_ret_summary[4]),
            "max_day": int(first_ret_summary[5]),
            "d1_count": int(first_ret_summary[6]),
            "d1_share_of_returning_pct": round(int(first_ret_summary[6]) / int(first_ret_summary[0]) * 100.0, 2),
            "d2_7_count": int(first_ret_summary[7]),
            "d2_7_share_of_returning_pct": round(int(first_ret_summary[7]) / int(first_ret_summary[0]) * 100.0, 2),
            "after_d7_count": int(first_ret_summary[8]),
            "by_day": _df_to_records(first_ret_hist_df),
        },
        "engagement": {
            "total_users": total_users,
            "single_login_users": single_users,
            "single_login_pct": round(single_users / total_users * 100.0, 2),
            "returning_users": ret_users,
            "returning_pct": round(ret_users / total_users * 100.0, 2),
            "mean_logins": float(dist_row[3]),
            "std_logins": float(dist_row[4]),
            "median_logins": float(dist_row[5]),
            "p75_logins": float(dist_row[6]),
            "p90_logins": float(dist_row[7]),
            "p99_logins": float(dist_row[8]),
            "max_logins": int(dist_row[9]),
            "avg_gap_days": float(gap_row[0]),
            "median_gap_days": float(gap_row[1]),
            "total_logins": total_logins,
            "top1_pct_logins": int(conc_row[1]),
            "top1_pct_share": round(int(conc_row[1]) / total_logins * 100.0, 2),
            "top5_pct_logins": int(conc_row[2]),
            "top5_pct_share": round(int(conc_row[2]) / total_logins * 100.0, 2),
            "top10_pct_logins": int(conc_row[3]),
            "top10_pct_share": round(int(conc_row[3]) / total_logins * 100.0, 2),
            "tiers": _df_to_records(tiers_df),
        },
        "stability": {
            "yearly_2013_2020": _df_to_records(yearly_df),
            "weekday_vs_weekend_2018_2020": _df_to_records(weekday_df),
        },
        "monthly_activity": _df_to_records(monthly_df),
    }

    (outputs_dir / "metrics_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary
