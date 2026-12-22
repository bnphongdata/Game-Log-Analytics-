"""Kiểm thử tính nhất quán số liệu, DuckDB SQL và liên kết Power BI cho Game Log Analytics."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from game_log_analytics.analysis import two_proportion_ztest, wilson_ci
from game_log_analytics.powerbi import _parse_tmdl_symbols, _walk_bindings


def test_wilson_ci() -> None:
    low, high = wilson_ci(20071, 998952)
    assert 1.98 < low < 2.01 < high < 2.04
    assert wilson_ci(0, 0) == (0.0, 0.0)


def test_dynamic_partial_month_sql_logic() -> None:
    """Đảm bảo kiểm tra kỳ chưa đủ tháng tính động theo lịch (kể cả năm nhuận)."""
    con = duckdb.connect(database=":memory:")
    rows = con.execute(
        """
        WITH sample(ym, days_observed) AS (
            VALUES
                ('2019-02', 28),
                ('2020-02', 28),
                ('2020-02', 29),
                ('2020-08', 31),
                ('2020-09', 23)
        )
        SELECT
            ym,
            days_observed,
            (
                days_observed
                < EXTRACT(DAY FROM (STRPTIME(ym || '-01', '%Y-%m-%d') + INTERVAL 1 MONTH - INTERVAL 1 DAY))
            ) AS is_partial_month
        FROM sample
        ORDER BY ym, days_observed
        """
    ).fetchall()
    con.close()
    assert rows == [
        ("2019-02", 28, False),
        ("2020-02", 28, True),
        ("2020-02", 29, False),
        ("2020-08", 31, False),
        ("2020-09", 23, True),
    ]


def test_maturity_window_logic_synthetic() -> None:
    """Kiểm thử Classic/Rolling Retention trên tập nhỏ để xác minh lọc độ chín cohort."""
    con = duckdb.connect(database=":memory:")
    res = con.execute(
        """
        WITH reg(uid, reg_date) AS (
            VALUES
                (1, DATE '2020-09-01'),
                (2, DATE '2020-09-01'),
                (3, DATE '2020-09-10')
        ),
        auth(uid, auth_date) AS (
            VALUES
                (1, DATE '2020-09-01'),
                (1, DATE '2020-09-03'),
                (2, DATE '2020-09-01'),
                (3, DATE '2020-09-10'),
                (3, DATE '2020-09-11')
        ),
        bounds AS (SELECT DATE '2020-09-11' AS max_date),
        u AS (
            SELECT
                r.uid,
                r.reg_date,
                MAX((a.auth_date - r.reg_date)::INT) AS max_day,
                MAX(CASE WHEN (a.auth_date - r.reg_date)::INT = 2 THEN 1 ELSE 0 END) AS d2
            FROM reg r
            JOIN auth a USING (uid)
            GROUP BY r.uid, r.reg_date
        )
        SELECT
            SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 2 DAY THEN 1 ELSE 0 END) AS eligible_d2,
            SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 2 DAY THEN u.d2 ELSE 0 END) AS classic_d2,
            SUM(CASE WHEN u.reg_date <= b.max_date - INTERVAL 2 DAY AND u.max_day >= 2 THEN 1 ELSE 0 END) AS rolling_d2
        FROM u CROSS JOIN bounds b
        """
    ).fetchone()
    con.close()
    # uid=3 mới đủ 1 ngày tuổi (reg 2020-09-10, max 2020-09-11) nên phải bị loại khỏi mẫu số D2
    assert res == (2, 1, 1)


def test_two_proportion_ztest() -> None:
    # Hai nhóm tương đương -> p-value lớn
    same = two_proportion_ztest(3699, 181982, 3637, 182573)
    assert same["p_value"] > 0.05
    # Khác biệt rất rõ -> p-value gần 0
    diff = two_proportion_ztest(200, 1000, 100, 1000)
    assert diff["p_value"] < 0.001
    assert two_proportion_ztest(0, 0, 0, 0)["p_value"] == 1.0


def test_metrics_summary_integrity() -> None:
    root = Path(__file__).resolve().parents[1]
    metrics_path = root / "reports" / "outputs" / "metrics_summary.json"
    if not metrics_path.exists():
        pytest.skip("Chưa có reports/outputs/metrics_summary.json")

    m = json.loads(metrics_path.read_text(encoding="utf-8"))
    audit = m["data_audit"]
    assert audit["reg_rows"] == 1000000
    assert audit["reg_unique_uids"] == 1000000
    assert audit["auth_rows"] == 9601013
    assert audit["auth_unique_uid_dates"] == 9601013
    assert audit["auth_before_reg"] == 0
    assert audit["orphan_auth_uids"] == 0

    tiers = m["engagement"]["tiers"]
    assert sum(t["users"] for t in tiers) == 1000000
    assert sum(t["total_logins"] for t in tiers) == 9601013
    assert m["engagement"]["avg_gap_days"] == pytest.approx(4.0, abs=0.05)

    assert m["first_return"]["after_d7_count"] == 0
    assert m["first_return"]["d1_count"] + m["first_return"]["d2_7_count"] == m["first_return"]["returning_users"]
    assert "proportion_tests" in m["ab_scope_check"]
    assert m["ab_scope_check"]["proportion_tests"]["d1_a_vs_b"]["p_value"] > 0.05
    assert m["ab_scope_check"]["proportion_tests"]["d7_a_vs_b"]["p_value"] > 0.05


def test_sql_audit_reconciliation() -> None:
    root = Path(__file__).resolve().parents[1]
    if not (root / "reg_data.csv").exists() or not (root / "auth_data.csv").exists():
        pytest.skip("Thiếu dữ liệu thô CSV")

    con = duckdb.connect(database=":memory:")
    reg_p = (root / "reg_data.csv").resolve().as_posix()
    auth_p = (root / "auth_data.csv").resolve().as_posix()
    row = con.execute(
        f"""
        SELECT
            (SELECT COUNT(*) FROM read_csv('{reg_p}', delim=';', header=true)),
            (SELECT COUNT(*) FROM read_csv('{auth_p}', delim=';', header=true))
        """
    ).fetchone()
    con.close()
    assert row == (1000000, 9601013)


def test_powerbi_gold_and_bindings() -> None:
    pbi_dir = Path(__file__).resolve().parents[1] / "bi" / "powerbi_project"
    data_dir = pbi_dir / "data"
    if not data_dir.exists():
        pytest.skip("Chưa xuất bảng Gold CSV cho Power BI")

    dim_m = pd.read_csv(data_dir / "dim_month.csv")
    fact_m = pd.read_csv(data_dir / "fact_monthly_activity.csv")
    fact_r = pd.read_csv(data_dir / "fact_retention_curve.csv")
    fact_t = pd.read_csv(data_dir / "fact_engagement_tiers.csv")
    fact_y = pd.read_csv(data_dir / "fact_yearly_cohort.csv")

    assert set(fact_m["month_sk"]).issubset(set(dim_m["month_sk"]))
    assert 0 not in set(dim_m["year_num"])
    assert len(fact_r) == 35
    assert len(fact_y) == 8
    assert fact_t["users"].sum() == 1000000
    assert fact_t["total_logins"].sum() == 9601013

    valid_cols, valid_msrs = _parse_tmdl_symbols(
        pbi_dir / "GamelyticsGameLog.SemanticModel" / "definition" / "tables"
    )
    pages_dir = pbi_dir / "GamelyticsGameLog.Report" / "definition" / "pages"
    visual_files = list(pages_dir.rglob("visual.json"))
    mobile_files = list(pages_dir.rglob("mobile.json"))
    assert len(visual_files) == 22
    assert len(mobile_files) == 22

    for vf in visual_files:
        data = json.loads(vf.read_text(encoding="utf-8"))
        assert "$schema" not in data.get("visual", {})
        cols: set[tuple[str, str]] = set()
        msrs: set[tuple[str, str]] = set()
        _walk_bindings(data, cols, msrs)
        for c in cols:
            assert c in valid_cols, f"Thiếu cột {c} trong {vf}"
        for m in msrs:
            assert m in valid_msrs, f"Thiếu measure {m} trong {vf}"

    # Đảm bảo không còn measure dùng AVERAGE không trọng số trên cột phần trăm
    tables_dir = pbi_dir / "GamelyticsGameLog.SemanticModel" / "definition" / "tables"
    for tmdl in tables_dir.glob("*.tmdl"):
        text = tmdl.read_text(encoding="utf-8")
        assert "_pct])" not in text or "AVERAGE(" not in text or "cohort_rolling_d1_pct" not in text
        for line in text.splitlines():
            if line.strip().startswith("measure "):
                assert "AVERAGE(" not in line or "avg_dau" in line or "mau" in line, (
                    f"Phát hiện AVERAGE không trọng số trong {tmdl.name}: {line}"
                )
