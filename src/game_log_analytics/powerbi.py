"""Xuất 5 bảng Gold tổng hợp (< 5 KB), dựng Power BI Desktop + Mobile (.pbip) và kiểm tra liên kết TMDL."""

from __future__ import annotations

import json
import re
import shutil
import urllib.request
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import pandas as pd
from jsonschema import Draft7Validator, Draft202012Validator, validators
from referencing import Registry, Resource


def export_gold_tables(metrics_path: Path, out_data_dir: Path) -> dict[str, int]:
    """Xuất 5 bảng Gold tổng hợp từ metrics_summary.json để Power BI nạp nhanh."""
    out_data_dir.mkdir(parents=True, exist_ok=True)
    summary = json.loads(metrics_path.read_text(encoding="utf-8"))

    # 1. dim_month (21 tháng hợp lệ 2019-01..2020-09, không chứa dòng Unknown thừa gây nhiễu slicer)
    dim_month_rows = []
    fact_monthly_rows = []
    for idx, m in enumerate(summary["monthly_activity"], start=1):
        status = "Thiếu ngày (23/09)" if m["is_partial_month"] else "Đủ tháng"
        dim_month_rows.append(
            {
                "month_sk": idx,
                "ym": m["ym"],
                "year_num": int(m["year_num"]),
                "period_status": status,
                "days_observed": int(m["days_observed"]),
            }
        )
        fact_monthly_rows.append(
            {
                "month_sk": idx,
                "new_regs": int(m["new_regs"]),
                "avg_dau": float(m["avg_dau"]),
                "max_dau": int(m["max_dau"]),
                "mau": int(m["mau"]),
                "monthly_logins": int(m["monthly_logins"]),
                "d7_eligible_users": int(m["d7_eligible_users"]),
                "d7_retained_users": int(m["d7_retained_users"]),
                "rd1_eligible_users": int(m["rd1_eligible_users"]),
                "rd1_retained_users": int(m["rd1_retained_users"]),
                "cohort_d1_pct": float(m["cohort_d1_pct"]),
                "cohort_d7_pct": float(m["cohort_d7_pct"]),
                "cohort_rolling_d1_pct": float(m["cohort_rolling_d1_pct"]),
            }
        )

    dim_month = pd.DataFrame(dim_month_rows)
    fact_monthly = pd.DataFrame(fact_monthly_rows)

    # 2. fact_retention_curve (D1..D35 — bỏ D0 = 100% để đường cong D1-D35 không bị ép dẹt)
    rolling_map = {int(v["day_n"]): float(v["rolling_retention_pct"]) for v in summary["retention"]["rolling_milestones"].values()}
    first_ret_map = {int(r["day_n"]): r for r in summary["first_return"]["by_day"]}
    curve_rows = []
    for r in summary["retention"]["curve_d0_to_d35"]:
        d = int(r["day_n"])
        if d < 1:
            continue
        fr_item = first_ret_map.get(d, {})
        curve_rows.append(
            {
                "day_n": d,
                "day_label": f"D{d:02d}",
                "eligible_users": int(r["eligible_users"]),
                "retained_users": int(r["retained_users"]),
                "classic_retention_pct": round(float(r["classic_retention_pct"]), 4),
                "rolling_retention_pct": round(rolling_map[d], 4) if d in rolling_map else 0.0,
                "first_return_users": int(fr_item.get("users", 0)),
                "first_return_share_pct": float(fr_item.get("share_of_returning_pct", 0.0)),
            }
        )
    fact_retention = pd.DataFrame(curve_rows)

    # 3. fact_engagement_tiers (4 tầng gắn kết)
    tier_meta = {
        "1_day_only": ("1 ngày (Chỉ D0)", 1),
        "2_to_9_casual": ("2 - 9 ngày (Ngắn hạn)", 2),
        "10_to_99_core": ("10 - 99 ngày (Trung bình)", 3),
        "100_plus_power": ("100+ ngày (Chơi dài ngày)", 4),
    }
    tier_rows = []
    for t in summary["engagement"]["tiers"]:
        code = t["engagement_tier"]
        name, sort_ord = tier_meta[code]
        tier_rows.append(
            {
                "tier_code": code,
                "tier_name": name,
                "sort_order": sort_ord,
                "users": int(t["users"]),
                "user_share_pct": round(float(t["user_share_pct"]), 4),
                "total_logins": int(t["total_logins"]),
                "login_share_pct": round(float(t["login_share_pct"]), 4),
                "avg_logins": float(t["avg_logins"]),
                "median_lifespan_days": float(t["median_lifespan_days"]),
            }
        )
    fact_tiers = pd.DataFrame(tier_rows).sort_values("sort_order")

    # 4. fact_yearly_cohort (2013..2020)
    yearly_rows = [
        {
            "reg_year": int(y["reg_year"]),
            "cohort_users": int(y["cohort_users"]),
            "classic_d1_eligible": int(y["classic_d1_eligible"]),
            "classic_d1_retained": int(y["classic_d1_retained"]),
            "classic_d7_eligible": int(y["classic_d7_eligible"]),
            "classic_d7_retained": int(y["classic_d7_retained"]),
            "rolling_d1_eligible": int(y["rolling_d1_eligible"]),
            "rolling_d1_retained": int(y["rolling_d1_retained"]),
            "classic_d1_pct": float(y["classic_d1_pct"]),
            "classic_d7_pct": float(y["classic_d7_pct"]),
            "classic_d30_pct": float(y["classic_d30_pct"]),
            "rolling_d1_pct": float(y["rolling_d1_pct"]),
            "rolling_d7_pct": float(y["rolling_d7_pct"]),
        }
        for y in summary["stability"]["yearly_2013_2020"]
    ]
    fact_yearly = pd.DataFrame(yearly_rows)

    dim_month.to_csv(out_data_dir / "dim_month.csv", index=False, encoding="utf-8")
    fact_monthly.to_csv(out_data_dir / "fact_monthly_activity.csv", index=False, encoding="utf-8")
    fact_retention.to_csv(out_data_dir / "fact_retention_curve.csv", index=False, encoding="utf-8")
    fact_tiers.to_csv(out_data_dir / "fact_engagement_tiers.csv", index=False, encoding="utf-8")
    fact_yearly.to_csv(out_data_dir / "fact_yearly_cohort.csv", index=False, encoding="utf-8")

    return {
        "dim_month": len(dim_month),
        "fact_monthly_activity": len(fact_monthly),
        "fact_retention_curve": len(fact_retention),
        "fact_engagement_tiers": len(fact_tiers),
        "fact_yearly_cohort": len(fact_yearly),
    }


def _tag(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"gamelog:{seed}"))


def write_tmdl_model(pbi_dir: Path, data_dir: Path, avg_gap_days: float) -> None:
    """Sinh Semantic Model TMDL sạch (Auto Date/Time OFF, en-US DataFolder, DIVIDE an toàn)."""
    def_dir = pbi_dir / "GamelyticsGameLog.SemanticModel" / "definition"
    if def_dir.exists():
        shutil.rmtree(def_dir)
    (def_dir / "tables").mkdir(parents=True, exist_ok=True)
    (def_dir / "cultures").mkdir(parents=True, exist_ok=True)

    (def_dir / "database.tmdl").write_text(
        "database GamelyticsGameLogDB\n\tcompatibilityLevel: 1600\n",
        encoding="utf-8",
    )
    (def_dir / "cultures" / "en-US.tmdl").write_text(
        'cultureInfo en-US\n\n\tlinguisticMetadata =\n\t\t\t{\n\t\t\t  "Version": "1.0.0",\n\t\t\t  "Language": "en-US"\n\t\t\t}\n\t\tcontentType: json\n',
        encoding="utf-8",
    )
    (def_dir / "expressions.tmdl").write_text(
        f'/// Folder path containing Gold summary CSVs\nexpression DataFolder = "{str(data_dir.resolve())}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n\tlineageTag: {_tag("DataFolder")}\n\n\tannotation PBI_ResultType = Text\n',
        encoding="utf-8",
    )
    (def_dir / "model.tmdl").write_text(
        "\n".join(
            [
                "/// Note: fact_retention_curve, fact_engagement_tiers, and fact_yearly_cohort are intentionally disconnected pre-aggregated Gold tables at different grains.",
                "model GameLogModel",
                "\tculture: en-US",
                "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
                "\tdiscourageImplicitMeasures",
                "\tsourceQueryCulture: en-US",
                "\tdataAccessOptions",
                "\t\tlegacyRedirects",
                "\t\treturnErrorValuesAsNull",
                "",
                'annotation PBI_ProTooling = ["DevMode"]',
                'annotation PBI_QueryOrder = ["dim_month","fact_monthly_activity","fact_retention_curve","fact_engagement_tiers","fact_yearly_cohort","DataFolder"]',
                "",
                "ref table dim_month",
                "ref table fact_monthly_activity",
                "ref table fact_retention_curve",
                "ref table fact_engagement_tiers",
                "ref table fact_yearly_cohort",
                "",
                "ref cultureInfo en-US",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (def_dir / "relationships.tmdl").write_text(
        "\n".join(
            [
                "relationship fact_monthly_to_dim_month",
                "\tfromColumn: fact_monthly_activity.month_sk",
                "\ttoColumn: dim_month.month_sk",
                "",
            ]
        ),
        encoding="utf-8",
    )

    # Table 1: dim_month
    (def_dir / "tables" / "dim_month.tmdl").write_text(
        "\n".join(
            [
                "/// Monthly period dimension (2019-01 to 2020-09)",
                "table dim_month",
                f"\tlineageTag: {_tag('dim_month')}",
                "",
                "\tcolumn month_sk",
                "\t\tdataType: int64",
                "\t\tisHidden",
                "\t\tisUnique",
                "\t\tisKey",
                "\t\tisNullable: false",
                f"\t\tlineageTag: {_tag('dim_month.month_sk')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: month_sk",
                "",
                "\tcolumn ym",
                "\t\tdataType: string",
                f"\t\tlineageTag: {_tag('dim_month.ym')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: ym",
                "\t\tsortByColumn: month_sk",
                "",
                "\tcolumn year_num",
                "\t\tdataType: int64",
                f"\t\tlineageTag: {_tag('dim_month.year_num')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: year_num",
                "",
                "\tcolumn period_status",
                "\t\tdataType: string",
                f"\t\tlineageTag: {_tag('dim_month.period_status')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: period_status",
                "",
                "\tcolumn days_observed",
                "\t\tdataType: int64",
                f"\t\tlineageTag: {_tag('dim_month.days_observed')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: days_observed",
                "",
                "\tpartition dim_month = m",
                "\t\tmode: import",
                "\t\tsource =",
                "\t\t\t\tlet",
                '\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "\\dim_month.csv"), [Delimiter=",", Columns=5, Encoding=65001, QuoteStyle=QuoteStyle.None]),',
                "\t\t\t\t    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
                '\t\t\t\t    Typed = Table.TransformColumnTypes(PromotedHeaders, {{"month_sk", Int64.Type}, {"ym", type text}, {"year_num", Int64.Type}, {"period_status", type text}, {"days_observed", Int64.Type}}, "en-US")',
                "\t\t\t\tin",
                "\t\t\t\t    Typed",
                "",
            ]
        ),
        encoding="utf-8",
    )

    # Table 2: fact_monthly_activity
    (def_dir / "tables" / "fact_monthly_activity.tmdl").write_text(
        "\n".join(
            [
                "/// Monthly DAU, MAU, registrations and cohort retention",
                "table fact_monthly_activity",
                f"\tlineageTag: {_tag('fact_monthly_activity')}",
                "",
                "\tmeasure 'Monthly New Regs' = SUM('fact_monthly_activity'[new_regs])",
                "\t\tformatString: #,##0",
                "\t\tdisplayFolder: 01 Growth & Activity",
                f"\t\tlineageTag: {_tag('msr.new_regs')}",
                "",
                "\tmeasure 'Monthly Logins' = SUM('fact_monthly_activity'[monthly_logins])",
                "\t\tformatString: #,##0",
                "\t\tdisplayFolder: 01 Growth & Activity",
                f"\t\tlineageTag: {_tag('msr.m_logins')}",
                "",
                "\tmeasure 'Peak MAU' = MAX('fact_monthly_activity'[mau])",
                "\t\tformatString: #,##0",
                "\t\tdisplayFolder: 01 Growth & Activity",
                f"\t\tlineageTag: {_tag('msr.peak_mau')}",
                "",
                "\tmeasure 'Avg Daily DAU' = AVERAGE('fact_monthly_activity'[avg_dau])",
                "\t\tformatString: #,##0",
                "\t\tdisplayFolder: 01 Growth & Activity",
                f"\t\tlineageTag: {_tag('msr.avg_dau')}",
                "",
                "\tmeasure 'Stickiness %' = DIVIDE(AVERAGE('fact_monthly_activity'[avg_dau]), AVERAGE('fact_monthly_activity'[mau]), 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 01 Growth & Activity",
                f"\t\tlineageTag: {_tag('msr.stickiness')}",
                "",
                "\tmeasure 'Monthly Cohort D7 %' = DIVIDE(SUM('fact_monthly_activity'[d7_retained_users]), SUM('fact_monthly_activity'[d7_eligible_users]), 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 02 Monthly Cohort",
                f"\t\tlineageTag: {_tag('msr.m_d7')}",
                "",
                "\tmeasure 'Monthly Rolling D1+ %' = DIVIDE(SUM('fact_monthly_activity'[rd1_retained_users]), SUM('fact_monthly_activity'[rd1_eligible_users]), 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 02 Monthly Cohort",
                f"\t\tlineageTag: {_tag('msr.m_rd1')}",
                "",
                "\tcolumn month_sk",
                "\t\tdataType: int64",
                "\t\tisHidden",
                "\t\tisNullable: false",
                f"\t\tlineageTag: {_tag('fma.month_sk')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: month_sk",
                "",
                *[
                    f"\tcolumn {col}\n\t\tdataType: {'double' if col in {'avg_dau', 'cohort_d1_pct', 'cohort_d7_pct', 'cohort_rolling_d1_pct'} else 'int64'}\n\t\tlineageTag: {_tag('fma.' + col)}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {col}\n"
                    for col in [
                        "new_regs",
                        "avg_dau",
                        "max_dau",
                        "mau",
                        "monthly_logins",
                        "d7_eligible_users",
                        "d7_retained_users",
                        "rd1_eligible_users",
                        "rd1_retained_users",
                        "cohort_d1_pct",
                        "cohort_d7_pct",
                        "cohort_rolling_d1_pct",
                    ]
                ],
                "\tpartition fact_monthly_activity = m",
                "\t\tmode: import",
                "\t\tsource =",
                "\t\t\t\tlet",
                '\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "\\fact_monthly_activity.csv"), [Delimiter=",", Columns=13, Encoding=65001, QuoteStyle=QuoteStyle.None]),',
                "\t\t\t\t    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
                '\t\t\t\t    Typed = Table.TransformColumnTypes(PromotedHeaders, {{"month_sk", Int64.Type}, {"new_regs", Int64.Type}, {"avg_dau", type number}, {"max_dau", Int64.Type}, {"mau", Int64.Type}, {"monthly_logins", Int64.Type}, {"d7_eligible_users", Int64.Type}, {"d7_retained_users", Int64.Type}, {"rd1_eligible_users", Int64.Type}, {"rd1_retained_users", Int64.Type}, {"cohort_d1_pct", type number}, {"cohort_d7_pct", type number}, {"cohort_rolling_d1_pct", type number}}, "en-US")',
                "\t\t\t\tin",
                "\t\t\t\t    Typed",
                "",
            ]
        ),
        encoding="utf-8",
    )

    # Table 3: fact_retention_curve (D1..D35)
    (def_dir / "tables" / "fact_retention_curve.tmdl").write_text(
        "\n".join(
            [
                "/// Maturity-windowed Classic Retention (D1..D35) and First Return Day distribution",
                "table fact_retention_curve",
                f"\tlineageTag: {_tag('fact_retention_curve')}",
                "",
                "\tmeasure 'Classic Retention %' = DIVIDE(SUM('fact_retention_curve'[retained_users]), SUM('fact_retention_curve'[eligible_users]), 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 01 Retention Curve",
                f"\t\tlineageTag: {_tag('msr.cls_curve')}",
                "",
                "\tmeasure 'First Return D1-D10 %' = IF(MAX('fact_retention_curve'[day_n]) <= 10, DIVIDE(SUM('fact_retention_curve'[first_return_share_pct]), 100, 0), BLANK())",
                "\t\tformatString: 0.0%",
                "\t\tdisplayFolder: 01 Retention Curve",
                f"\t\tlineageTag: {_tag('msr.fr_curve')}",
                "",
                "\tmeasure 'Classic D1 %' = CALCULATE(DIVIDE(MAX('fact_retention_curve'[classic_retention_pct]), 100, 0), 'fact_retention_curve'[day_n] = 1)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 02 Retention Milestones",
                f"\t\tlineageTag: {_tag('msr.cls_d1')}",
                "",
                "\tmeasure 'Classic D6 Peak %' = CALCULATE(DIVIDE(MAX('fact_retention_curve'[classic_retention_pct]), 100, 0), 'fact_retention_curve'[day_n] = 6)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 02 Retention Milestones",
                f"\t\tlineageTag: {_tag('msr.cls_d6')}",
                "",
                "\tmeasure 'Classic D7 %' = CALCULATE(DIVIDE(MAX('fact_retention_curve'[classic_retention_pct]), 100, 0), 'fact_retention_curve'[day_n] = 7)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 02 Retention Milestones",
                f"\t\tlineageTag: {_tag('msr.cls_d7')}",
                "",
                "\tmeasure 'Rolling D1+ %' = CALCULATE(DIVIDE(MAX('fact_retention_curve'[rolling_retention_pct]), 100, 0), 'fact_retention_curve'[day_n] = 1)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 02 Retention Milestones",
                f"\t\tlineageTag: {_tag('msr.rol_d1')}",
                "",
                "\tcolumn day_n",
                "\t\tdataType: int64",
                "\t\tisUnique",
                "\t\tisKey",
                "\t\tisNullable: false",
                f"\t\tlineageTag: {_tag('frc.day_n')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: day_n",
                "",
                "\tcolumn day_label",
                "\t\tdataType: string",
                f"\t\tlineageTag: {_tag('frc.day_label')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: day_label",
                "\t\tsortByColumn: day_n",
                "",
                *[
                    f"\tcolumn {col}\n\t\tdataType: {'double' if 'pct' in col else 'int64'}\n\t\tlineageTag: {_tag('frc.' + col)}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {col}\n"
                    for col in [
                        "eligible_users",
                        "retained_users",
                        "classic_retention_pct",
                        "rolling_retention_pct",
                        "first_return_users",
                        "first_return_share_pct",
                    ]
                ],
                "\tpartition fact_retention_curve = m",
                "\t\tmode: import",
                "\t\tsource =",
                "\t\t\t\tlet",
                '\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "\\fact_retention_curve.csv"), [Delimiter=",", Columns=8, Encoding=65001, QuoteStyle=QuoteStyle.None]),',
                "\t\t\t\t    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
                '\t\t\t\t    Typed = Table.TransformColumnTypes(PromotedHeaders, {{"day_n", Int64.Type}, {"day_label", type text}, {"eligible_users", Int64.Type}, {"retained_users", Int64.Type}, {"classic_retention_pct", type number}, {"rolling_retention_pct", type number}, {"first_return_users", Int64.Type}, {"first_return_share_pct", type number}}, "en-US")',
                "\t\t\t\tin",
                "\t\t\t\t    Typed",
                "",
            ]
        ),
        encoding="utf-8",
    )

    # Table 4: fact_engagement_tiers
    (def_dir / "tables" / "fact_engagement_tiers.tmdl").write_text(
        "\n".join(
            [
                "/// Player engagement tiers across 1,000,000 users and 9,601,013 login days",
                "table fact_engagement_tiers",
                f"\tlineageTag: {_tag('fact_engagement_tiers')}",
                "",
                "\tmeasure 'Total Players' = SUM('fact_engagement_tiers'[users])",
                "\t\tformatString: #,##0",
                "\t\tdisplayFolder: 01 Engagement Overview",
                f"\t\tlineageTag: {_tag('msr.tot_players')}",
                "",
                "\tmeasure 'Total Logins' = SUM('fact_engagement_tiers'[total_logins])",
                "\t\tformatString: #,##0",
                "\t\tdisplayFolder: 01 Engagement Overview",
                f"\t\tlineageTag: {_tag('msr.tot_logins')}",
                "",
                "\tmeasure 'User Share %' = DIVIDE(SUM('fact_engagement_tiers'[users]), CALCULATE(SUM('fact_engagement_tiers'[users]), ALLSELECTED('fact_engagement_tiers')), 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 01 Engagement Overview",
                f"\t\tlineageTag: {_tag('msr.u_share')}",
                "",
                "\tmeasure 'Login Share %' = DIVIDE(SUM('fact_engagement_tiers'[total_logins]), CALCULATE(SUM('fact_engagement_tiers'[total_logins]), ALLSELECTED('fact_engagement_tiers')), 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 01 Engagement Overview",
                f"\t\tlineageTag: {_tag('msr.l_share')}",
                "",
                "\tmeasure 'Day-0 Churn %' = DIVIDE(CALCULATE(SUM('fact_engagement_tiers'[users]), 'fact_engagement_tiers'[tier_code] = \"1_day_only\"), [Total Players], 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 01 Engagement Overview",
                f"\t\tlineageTag: {_tag('msr.d0_churn')}",
                "",
                "\tmeasure 'Avg Logins per Player' = DIVIDE([Total Logins], [Total Players], 0)",
                "\t\tformatString: #,##0.00",
                "\t\tdisplayFolder: 01 Engagement Overview",
                f"\t\tlineageTag: {_tag('msr.avg_logins_p')}",
                "",
                "\t/// Global pre-aggregated inter-login gap (days) from DuckDB pipeline; static across table slicers by design.",
                f"\tmeasure 'Avg Return Gap (Days)' = {avg_gap_days:.2f}",
                "\t\tformatString: 0.00",
                "\t\tdisplayFolder: 01 Engagement Overview",
                f"\t\tlineageTag: {_tag('msr.avg_gap')}",
                "",
                "\tcolumn tier_code",
                "\t\tdataType: string",
                "\t\tisUnique",
                "\t\tisKey",
                "\t\tisNullable: false",
                f"\t\tlineageTag: {_tag('fet.tier_code')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: tier_code",
                "",
                "\tcolumn tier_name",
                "\t\tdataType: string",
                f"\t\tlineageTag: {_tag('fet.tier_name')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: tier_name",
                "\t\tsortByColumn: sort_order",
                "",
                "\tcolumn sort_order",
                "\t\tdataType: int64",
                "\t\tisHidden",
                f"\t\tlineageTag: {_tag('fet.sort_order')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: sort_order",
                "",
                *[
                    f"\tcolumn {col}\n\t\tdataType: {'double' if ('pct' in col or col in {'avg_logins', 'median_lifespan_days'}) else 'int64'}\n\t\tlineageTag: {_tag('fet.' + col)}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {col}\n"
                    for col in [
                        "users",
                        "user_share_pct",
                        "total_logins",
                        "login_share_pct",
                        "avg_logins",
                        "median_lifespan_days",
                    ]
                ],
                "\tpartition fact_engagement_tiers = m",
                "\t\tmode: import",
                "\t\tsource =",
                "\t\t\t\tlet",
                '\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "\\fact_engagement_tiers.csv"), [Delimiter=",", Columns=9, Encoding=65001, QuoteStyle=QuoteStyle.None]),',
                "\t\t\t\t    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
                '\t\t\t\t    Typed = Table.TransformColumnTypes(PromotedHeaders, {{"tier_code", type text}, {"tier_name", type text}, {"sort_order", Int64.Type}, {"users", Int64.Type}, {"user_share_pct", type number}, {"total_logins", Int64.Type}, {"login_share_pct", type number}, {"avg_logins", type number}, {"median_lifespan_days", type number}}, "en-US")',
                "\t\t\t\tin",
                "\t\t\t\t    Typed",
                "",
            ]
        ),
        encoding="utf-8",
    )

    # Table 5: fact_yearly_cohort (2013..2020)
    (def_dir / "tables" / "fact_yearly_cohort.tmdl").write_text(
        "\n".join(
            [
                "/// Yearly cohort retention stability (2013 to 2020)",
                "table fact_yearly_cohort",
                f"\tlineageTag: {_tag('fact_yearly_cohort')}",
                "",
                "\tmeasure 'Yearly Rolling D1+ %' = DIVIDE(SUM('fact_yearly_cohort'[rolling_d1_retained]), SUM('fact_yearly_cohort'[rolling_d1_eligible]), 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 01 Yearly Cohort",
                f"\t\tlineageTag: {_tag('msr.yr_rd1')}",
                "",
                "\tmeasure 'Yearly Classic D7 %' = DIVIDE(SUM('fact_yearly_cohort'[classic_d7_retained]), SUM('fact_yearly_cohort'[classic_d7_eligible]), 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 01 Yearly Cohort",
                f"\t\tlineageTag: {_tag('msr.yr_d7')}",
                "",
                "\tmeasure 'Yearly Classic D1 %' = DIVIDE(SUM('fact_yearly_cohort'[classic_d1_retained]), SUM('fact_yearly_cohort'[classic_d1_eligible]), 0)",
                "\t\tformatString: 0.00%",
                "\t\tdisplayFolder: 01 Yearly Cohort",
                f"\t\tlineageTag: {_tag('msr.yr_d1')}",
                "",
                "\tcolumn reg_year",
                "\t\tdataType: int64",
                "\t\tisUnique",
                "\t\tisKey",
                "\t\tisNullable: false",
                f"\t\tlineageTag: {_tag('fyc.reg_year')}",
                "\t\tsummarizeBy: none",
                "\t\tsourceColumn: reg_year",
                "",
                *[
                    f"\tcolumn {col}\n\t\tdataType: {'double' if 'pct' in col else 'int64'}\n\t\tlineageTag: {_tag('fyc.' + col)}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {col}\n"
                    for col in [
                        "cohort_users",
                        "classic_d1_eligible",
                        "classic_d1_retained",
                        "classic_d7_eligible",
                        "classic_d7_retained",
                        "rolling_d1_eligible",
                        "rolling_d1_retained",
                        "classic_d1_pct",
                        "classic_d7_pct",
                        "classic_d30_pct",
                        "rolling_d1_pct",
                        "rolling_d7_pct",
                    ]
                ],
                "\tpartition fact_yearly_cohort = m",
                "\t\tmode: import",
                "\t\tsource =",
                "\t\t\t\tlet",
                '\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "\\fact_yearly_cohort.csv"), [Delimiter=",", Columns=13, Encoding=65001, QuoteStyle=QuoteStyle.None]),',
                "\t\t\t\t    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
                '\t\t\t\t    Typed = Table.TransformColumnTypes(PromotedHeaders, {{"reg_year", Int64.Type}, {"cohort_users", Int64.Type}, {"classic_d1_eligible", Int64.Type}, {"classic_d1_retained", Int64.Type}, {"classic_d7_eligible", Int64.Type}, {"classic_d7_retained", Int64.Type}, {"rolling_d1_eligible", Int64.Type}, {"rolling_d1_retained", Int64.Type}, {"classic_d1_pct", type number}, {"classic_d7_pct", type number}, {"classic_d30_pct", type number}, {"rolling_d1_pct", type number}, {"rolling_d7_pct", type number}}, "en-US")',
                "\t\t\t\tin",
                "\t\t\t\t    Typed",
                "",
            ]
        ),
        encoding="utf-8",
    )


def _lit(val: str) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": f"'{val}'"}}}


def _num(val: int | float) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": f"{val}D"}}}


def _int_lit(val: int) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": f"{val}L"}}}


def _bool(val: bool) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": "true" if val else "false"}}}


def _solid(hex_color: str) -> dict[str, Any]:
    return {"solid": {"color": _lit(hex_color)}}


def _proj_col(entity: str, prop: str, display: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
        "queryRef": f"{entity}.{prop}",
        "nativeQueryRef": display or prop,
    }
    if display:
        out["displayName"] = display
    return out


def _proj_msr(entity: str, prop: str, display: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "field": {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
        "queryRef": f"{entity}.{prop}",
        "nativeQueryRef": display or prop,
    }
    if display:
        out["displayName"] = display
    return out


def _bottom_right_shadow() -> list[dict[str, Any]]:
    return [
        {
            "properties": {
                "show": _bool(True),
                "color": _solid("#0F172A"),
                "preset": _lit("BottomRight"),
                "position": _lit("Outer"),
                "transparency": _num(86),
            }
        }
    ]


def _container_chrome(
    *,
    title: str | None = None,
    subtitle: str | None = None,
    bg_color: str = "#FFFFFF",
    border_color: str = "#D4E1F0",
    radius: int = 16,
    title_color: str = "#0F325C",
    title_align: str = "center",
    title_size: float = 10.0,
) -> dict[str, Any]:
    chrome: dict[str, Any] = {
        "background": [{"properties": {"show": _bool(True), "color": _solid(bg_color), "transparency": _num(0)}}],
        "border": [
            {
                "properties": {
                    "show": _bool(True),
                    "color": _solid(border_color),
                    "radius": _num(radius),
                    "width": _num(1),
                }
            }
        ],
        "dropShadow": _bottom_right_shadow(),
    }
    if title is not None:
        chrome["title"] = [
            {
                "properties": {
                    "show": _bool(True),
                    "text": _lit(title),
                    "fontColor": _solid(title_color),
                    "fontSize": _num(title_size),
                    "fontFamily": _lit("Segoe UI Semibold"),
                    "alignment": _lit(title_align),
                }
            }
        ]
    else:
        chrome["title"] = [{"properties": {"show": _bool(False)}}]
    if subtitle is not None:
        chrome["subTitle"] = [
            {
                "properties": {
                    "show": _bool(True),
                    "text": _lit(subtitle),
                    "fontColor": _solid("#64748B"),
                    "fontSize": _num(8.5),
                    "fontFamily": _lit("Segoe UI"),
                    "alignment": _lit(title_align),
                }
            }
        ]
    return chrome


def _shell(name: str, x: int, y: int, w: int, h: int, z: int, tab_order: int, visual: dict[str, Any]) -> dict[str, Any]:
    return {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.0.0/schema.json",
        "name": name,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": tab_order},
        "visual": visual,
    }


def make_banner(name: str, x: int, y: int, w: int, h: int, z: int, tab_order: int, title: str) -> dict[str, Any]:
    return _shell(
        name,
        x,
        y,
        w,
        h,
        z,
        tab_order,
        {
            "visualType": "textbox",
            "objects": {
                "general": [
                    {
                        "properties": {
                            "paragraphs": [
                                {
                                    "textRuns": [
                                        {
                                            "value": title,
                                            "textStyle": {
                                                "fontWeight": "bold",
                                                "fontFamily": "Segoe UI Semibold",
                                                "fontSize": "17pt",
                                                "color": "#FFFFFF",
                                            },
                                        }
                                    ],
                                    "horizontalTextAlignment": "center",
                                }
                            ]
                        }
                    }
                ]
            },
            "visualContainerObjects": _container_chrome(
                title=None, bg_color="#0F325C", border_color="#0F325C", radius=16
            ),
        },
    )


def make_slicer(
    name: str, x: int, y: int, w: int, h: int, z: int, tab_order: int, title: str, entity: str, col: str
) -> dict[str, Any]:
    proj = _proj_col(entity, col, title)
    proj["active"] = True
    return _shell(
        name,
        x,
        y,
        w,
        h,
        z,
        tab_order,
        {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [proj]}}},
            "objects": {
                "data": [{"properties": {"mode": _lit("Dropdown")}}],
                "header": [{"properties": {"show": _bool(False)}}],
                "selection": [
                    {
                        "properties": {
                            "selectAllCheckboxEnabled": _bool(True),
                            "singleSelect": _bool(False),
                        }
                    }
                ],
                "items": [
                    {
                        "properties": {
                            "fontColor": _solid("#0F325C"),
                            "background": _solid("#EDF4FC"),
                            "fontSize": _num(9.5),
                            "fontFamily": _lit("Segoe UI Semibold"),
                        }
                    }
                ],
            },
            "visualContainerObjects": _container_chrome(
                title=title, title_color="#0F325C", title_align="left", title_size=9.5, radius=14
            ),
            "drillFilterOtherVisuals": True,
        },
    )


def make_kpi(
    name: str,
    x: int,
    y: int,
    w: int,
    h: int,
    z: int,
    tab_order: int,
    title: str,
    subtitle: str,
    entity: str,
    measure: str,
    val_size: float = 19.0,
) -> dict[str, Any]:
    proj = _proj_msr(entity, measure, title)
    proj["active"] = True
    return _shell(
        name,
        x,
        y,
        w,
        h,
        z,
        tab_order,
        {
            "visualType": "card",
            "query": {"queryState": {"Values": {"projections": [proj]}}},
            "objects": {
                "labels": [
                    {
                        "properties": {
                            "color": _solid("#0F325C"),
                            "fontSize": _num(val_size),
                            "fontFamily": _lit("Segoe UI Semibold"),
                            "labelDisplayUnits": _num(1),
                        }
                    }
                ],
                "categoryLabels": [{"properties": {"show": _bool(False)}}],
            },
            "visualContainerObjects": _container_chrome(
                title=title, subtitle=subtitle, title_color="#0F325C", title_align="center", title_size=9.2
            ),
            "drillFilterOtherVisuals": True,
        },
    )


def make_chart(
    name: str,
    visual_type: str,
    x: int,
    y: int,
    w: int,
    h: int,
    z: int,
    tab_order: int,
    title: str,
    cat: tuple[str, str, str],
    ys: list[tuple[str, str, str]],
    show_legend: bool = False,
    legend_pos: str = "Top",
    show_labels: bool = True,
) -> dict[str, Any]:
    cat_proj = _proj_col(*cat)
    cat_proj["active"] = True
    y_projs = [_proj_msr(*y_item) for y_item in ys]
    for p in y_projs:
        p["active"] = True

    objects: dict[str, Any] = {
        "labels": [
            {
                "properties": {
                    "show": _bool(show_labels),
                    "color": _solid("#1E293B"),
                    "fontSize": _num(8.5),
                    "fontFamily": _lit("Segoe UI Semibold"),
                    **(
                        {"labelPosition": _lit("OutsideEnd")}
                        if visual_type in {"clusteredBarChart", "clusteredColumnChart"}
                        else {}
                    ),
                }
            }
        ],
        "legend": [
            {
                "properties": {
                    "show": _bool(show_legend),
                    "position": _lit(legend_pos),
                    "fontSize": _num(8.5),
                    "labelColor": _solid("#334155"),
                }
            }
        ],
        "categoryAxis": [
            {"properties": {"showAxisTitle": _bool(False), "labelColor": _solid("#475569"), "fontSize": _num(8.5)}}
        ],
        "valueAxis": [
            {
                "properties": {
                    "showAxisTitle": _bool(False),
                    "gridlineShow": _bool(True),
                    "gridlineColor": _solid("#E2E8F0"),
                    "gridlineStyle": _lit("dashed"),
                    "labelColor": _solid("#64748B"),
                    "fontSize": _num(8.5),
                }
            }
        ],
    }

    return _shell(
        name,
        x,
        y,
        w,
        h,
        z,
        tab_order,
        {
            "visualType": visual_type,
            "query": {"queryState": {"Category": {"projections": [cat_proj]}, "Y": {"projections": y_projs}}},
            "objects": objects,
            "visualContainerObjects": _container_chrome(
                title=title, title_color="#0F325C", title_align="center", title_size=10.0
            ),
            "drillFilterOtherVisuals": True,
        },
    )


def make_table(
    name: str,
    x: int,
    y: int,
    w: int,
    h: int,
    z: int,
    tab_order: int,
    title: str,
    cols: list[tuple[str, str, str]],
    msrs: list[tuple[str, str, str]],
) -> dict[str, Any]:
    projs = [_proj_col(*c) for c in cols] + [_proj_msr(*m) for m in msrs]
    for p in projs:
        p["active"] = True
    return _shell(
        name,
        x,
        y,
        w,
        h,
        z,
        tab_order,
        {
            "visualType": "tableEx",
            "query": {"queryState": {"Values": {"projections": projs}}},
            "objects": {
                "columnHeaders": [
                    {
                        "properties": {
                            "backColor": _solid("#FFFFFF"),
                            "fontColor": _solid("#0F325C"),
                            "fontSize": _num(9.2),
                            "fontFamily": _lit("Segoe UI Semibold"),
                        }
                    }
                ],
                "values": [
                    {
                        "properties": {
                            "fontColorPrimary": _solid("#1E293B"),
                            "backColorPrimary": _solid("#EDF4FC"),
                            "backColorSecondary": _solid("#DCE9F8"),
                            "fontSize": _num(8.5),
                        }
                    }
                ],
                "grid": [
                    {
                        "properties": {
                            "gridHorizontal": _bool(True),
                            "gridHorizontalColor": _solid("#FFFFFF"),
                            "gridVertical": _bool(True),
                            "gridVerticalColor": _solid("#FFFFFF"),
                            "rowPadding": _int_lit(4),
                        }
                    }
                ],
            },
            "visualContainerObjects": _container_chrome(
                title=title, title_color="#0F325C", title_align="center", title_size=10.0
            ),
            "drillFilterOtherVisuals": True,
        },
    )


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def build_pbip_project(project_root: Path) -> Path:
    """Dựng đầy đủ .pbip + .SemanticModel + 3 trang PBIR (2 Desktop + 1 Mobile)."""
    pbi_dir = project_root / "bi" / "powerbi_project"
    data_dir = pbi_dir / "data"
    report_dir = pbi_dir / "GamelyticsGameLog.Report"

    if report_dir.exists():
        shutil.rmtree(report_dir)

    metrics_path = project_root / "reports" / "outputs" / "metrics_summary.json"
    summary = json.loads(metrics_path.read_text(encoding="utf-8"))
    export_gold_tables(metrics_path, data_dir)
    write_tmdl_model(pbi_dir, data_dir, float(summary["engagement"]["avg_gap_days"]))

    _write_json(
        pbi_dir / "GamelyticsGameLog.pbip",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
            "version": "1.0",
            "artifacts": [{"report": {"path": "GamelyticsGameLog.Report"}}],
            "settings": {"enableAutoRecovery": True},
        },
    )
    _write_json(
        pbi_dir / "GamelyticsGameLog.SemanticModel" / ".platform",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": "SemanticModel", "displayName": "GamelyticsGameLog"},
            "config": {"version": "2.0", "logicalId": _tag("platform.sm")},
        },
    )
    _write_json(
        pbi_dir / "GamelyticsGameLog.SemanticModel" / "definition.pbism",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
            "version": "4.2",
            "settings": {},
        },
    )
    _write_json(
        report_dir / ".platform",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": "Report", "displayName": "GamelyticsGameLog"},
            "config": {"version": "2.0", "logicalId": _tag("platform.rep")},
        },
    )
    _write_json(
        report_dir / "definition.pbir",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
            "version": "4.0",
            "datasetReference": {"byPath": {"path": "../GamelyticsGameLog.SemanticModel"}},
        },
    )

    theme = {
        "name": "NavyIceBentoTheme",
        "dataColors": ["#0F325C", "#0F766E", "#4B7BEC", "#D97706", "#B91C1C", "#64748B"],
        "background": "#EDF2F9",
        "foreground": "#1E293B",
        "tableAccent": "#2E75B6",
        "textClasses": {
            "title": {"fontFace": "Segoe UI Semibold", "color": "#0F325C", "fontSize": 10.0},
            "header": {"fontFace": "Segoe UI Semibold", "color": "#0F325C", "fontSize": 10.0},
            "label": {"fontFace": "Segoe UI", "color": "#64748B", "fontSize": 8.5},
            "callout": {"fontFace": "Segoe UI Semibold", "color": "#0F325C", "fontSize": 19},
        },
        "visualStyles": {
            "*": {
                "*": {
                    "background": [{"color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
                    "border": [{"show": True, "color": {"solid": {"color": "#D4E1F0"}}, "radius": 16}],
                    "dropShadow": [
                        {
                            "show": True,
                            "color": {"solid": {"color": "#0F172A"}},
                            "preset": "BottomRight",
                            "position": "Outer",
                            "transparency": 86,
                        }
                    ],
                }
            }
        },
    }
    _write_json(report_dir / "StaticResources" / "RegisteredResources" / "NavyIceBentoTheme.json", theme)

    def_dir = report_dir / "definition"
    _write_json(
        def_dir / "version.json",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
            "version": "2.0.0",
        },
    )
    _write_json(
        def_dir / "report.json",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/2.0.0/schema.json",
            "themeCollection": {
                "baseTheme": {"name": "CY24SU10", "reportVersionAtImport": "5.59", "type": "SharedResources"},
                "customTheme": {"name": "NavyIceBentoTheme.json", "reportVersionAtImport": "5.59", "type": "RegisteredResources"},
            },
            "resourcePackages": [
                {
                    "name": "SharedResources",
                    "type": "SharedResources",
                    "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}],
                },
                {
                    "name": "RegisteredResources",
                    "type": "RegisteredResources",
                    "items": [{"name": "NavyIceBentoTheme.json", "path": "NavyIceBentoTheme.json", "type": "CustomTheme"}],
                },
            ],
            "settings": {"useStylableVisualContainerHeader": True},
        },
    )

    page_ids = ["pageGrowth", "pageRetention"]
    _write_json(
        def_dir / "pages" / "pages.json",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
            "pageOrder": page_ids,
            "activePageName": "pageGrowth",
        },
    )

    def write_page(
        page_id: str,
        display_name: str,
        visuals: list[dict[str, Any]],
        mobile_pos: dict[str, dict[str, int]],
        width: int = 1280,
        height: int = 720,
        display_option: str = "FitToPage",
    ) -> None:
        p_dir = def_dir / "pages" / page_id
        _write_json(
            p_dir / "page.json",
            {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.0.0/schema.json",
                "name": page_id,
                "displayName": display_name,
                "displayOption": display_option,
                "height": height,
                "width": width,
                "objects": {"background": [{"properties": {"color": _solid("#EDF2F9"), "transparency": _num(0)}}]},
            },
        )
        for v in visuals:
            v_dir = p_dir / "visuals" / v["name"]
            _write_json(v_dir / "visual.json", v)
            if v["name"] in mobile_pos:
                _write_json(
                    v_dir / "mobile.json",
                    {
                        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainerMobileState/2.0.0/schema.json",
                        "position": mobile_pos[v["name"]],
                    },
                )

    # PAGE 1: TỔNG QUAN TĂNG TRƯỞNG & GẮN KẾT (4 KPIs + 4 Visuals)
    p1_visuals = [
        make_banner("p1_banner", 16, 12, 844, 58, 100, 100, "TỔNG QUAN TĂNG TRƯỞNG & MỨC ĐỘ GẮN KẾT"),
        make_slicer("p1_slicer_year", 872, 12, 190, 58, 110, 110, "Năm", "dim_month", "year_num"),
        make_slicer("p1_slicer_status", 1074, 12, 190, 58, 120, 120, "Kỳ dữ liệu", "dim_month", "period_status"),
        make_kpi("p1_kpi_users", 16, 82, 300, 86, 200, 200, "TỔNG NGƯỜI CHƠI", "Duy nhất (1998 - 2020)", "fact_engagement_tiers", "Total Players"),
        make_kpi("p1_kpi_logins", 332, 82, 300, 86, 300, 300, "TỔNG LƯỢT ĐĂNG NHẬP", "TB 9,60 lần / người chơi", "fact_engagement_tiers", "Total Logins"),
        make_kpi("p1_kpi_mau", 648, 82, 300, 86, 400, 400, "MAU CAO NHẤT", "Theo bộ lọc tháng (2019 - 2020)", "fact_monthly_activity", "Peak MAU"),
        make_kpi("p1_kpi_stickiness", 964, 82, 300, 86, 500, 500, "STICKINESS (DAU / MAU)", "Trung bình kỳ đang chọn", "fact_monthly_activity", "Stickiness %"),
        make_chart(
            "p1_chart_mau",
            "lineChart",
            16,
            180,
            616,
            254,
            600,
            600,
            "TĂNG TRƯỞNG MAU, ĐĂNG KÝ MỚI & DAU TB (2019 - 2020)",
            ("dim_month", "ym", "Tháng"),
            [
                ("fact_monthly_activity", "Peak MAU", "MAU"),
                ("fact_monthly_activity", "Monthly New Regs", "Đăng ký mới"),
                ("fact_monthly_activity", "Avg Daily DAU", "DAU TB"),
            ],
            show_legend=True,
            legend_pos="Top",
            show_labels=False,
        ),
        make_chart(
            "p1_chart_stickiness",
            "lineChart",
            648,
            180,
            616,
            254,
            700,
            700,
            "TỶ LỆ GẮN KẾT STICKINESS THEO THÁNG (%)",
            ("dim_month", "ym", "Tháng"),
            [("fact_monthly_activity", "Stickiness %", "Stickiness")],
            show_legend=False,
            show_labels=False,
        ),
        make_chart(
            "p1_chart_tiers",
            "clusteredBarChart",
            16,
            446,
            616,
            258,
            800,
            800,
            "TỶ TRỌNG NGƯỜI CHƠI VS LƯỢT ĐĂNG NHẬP",
            ("fact_engagement_tiers", "tier_name", "Nhóm"),
            [
                ("fact_engagement_tiers", "User Share %", "% Người chơi"),
                ("fact_engagement_tiers", "Login Share %", "% Lượt đăng nhập"),
            ],
            show_legend=True,
            legend_pos="Top",
            show_labels=True,
        ),
        make_table(
            "p1_table_tiers",
            648,
            446,
            616,
            258,
            900,
            900,
            "CHI TIẾT 4 TẦNG GẮN KẾT NGƯỜI CHƠI",
            [("fact_engagement_tiers", "tier_name", "Nhóm gắn kết")],
            [
                ("fact_engagement_tiers", "Total Players", "Người chơi"),
                ("fact_engagement_tiers", "User Share %", "% User"),
                ("fact_engagement_tiers", "Total Logins", "Lượt ĐN"),
                ("fact_engagement_tiers", "Login Share %", "% Lưu lượng"),
                ("fact_engagement_tiers", "Avg Logins per Player", "TB phiên"),
            ],
        ),
    ]
    p1_mob = {
        "p1_banner": {"x": 8, "y": 8, "width": 308, "height": 48, "z": 100, "tabOrder": 100},
        "p1_slicer_year": {"x": 8, "y": 64, "width": 150, "height": 58, "z": 110, "tabOrder": 110},
        "p1_slicer_status": {"x": 166, "y": 64, "width": 150, "height": 58, "z": 120, "tabOrder": 120},
        "p1_kpi_users": {"x": 8, "y": 130, "width": 150, "height": 76, "z": 200, "tabOrder": 200},
        "p1_kpi_logins": {"x": 166, "y": 130, "width": 150, "height": 76, "z": 300, "tabOrder": 300},
        "p1_kpi_mau": {"x": 8, "y": 214, "width": 150, "height": 76, "z": 400, "tabOrder": 400},
        "p1_kpi_stickiness": {"x": 166, "y": 214, "width": 150, "height": 76, "z": 500, "tabOrder": 500},
        "p1_chart_mau": {"x": 8, "y": 298, "width": 308, "height": 210, "z": 600, "tabOrder": 600},
        "p1_chart_stickiness": {"x": 8, "y": 516, "width": 308, "height": 200, "z": 700, "tabOrder": 700},
        "p1_chart_tiers": {"x": 8, "y": 724, "width": 308, "height": 200, "z": 800, "tabOrder": 800},
        "p1_table_tiers": {"x": 8, "y": 932, "width": 308, "height": 210, "z": 900, "tabOrder": 900},
    }
    write_page("pageGrowth", "Tổng quan & Tăng trưởng", p1_visuals, p1_mob)

    # PAGE 2: PHÂN TÍCH GIỮ CHÂN & COHORT (4 KPIs + 4 Visuals)
    p2_visuals = [
        make_banner("p2_banner", 16, 12, 844, 58, 100, 100, "PHÂN TÍCH GIỮ CHÂN & COHORT (RETENTION)"),
        make_slicer("p2_slicer_year", 872, 12, 190, 58, 110, 110, "Năm", "dim_month", "year_num"),
        make_slicer("p2_slicer_status", 1074, 12, 190, 58, 120, 120, "Kỳ dữ liệu", "dim_month", "period_status"),
        make_kpi("p2_kpi_rd1", 16, 82, 300, 86, 200, 200, "ROLLING RETENTION D1+", "Quay lại >= 1 lần", "fact_retention_curve", "Rolling D1+ %"),
        make_kpi("p2_kpi_d1", 332, 82, 300, 86, 300, 300, "CLASSIC D1 / D6", "Thấp ở D1 (2,01%), cao nhất D6 (6,88%)", "fact_retention_curve", "Classic D6 Peak %"),
        make_kpi("p2_kpi_d0churn", 648, 82, 300, 86, 400, 400, "RỜI BỎ NGÀY 0", "Chỉ đăng nhập 1 ngày", "fact_engagement_tiers", "Day-0 Churn %"),
        make_kpi("p2_kpi_gap", 964, 82, 300, 86, 500, 500, "NHỊP QUAY LẠI (NGÀY)", "Khoảng cách TB giữa 2 phiên", "fact_engagement_tiers", "Avg Return Gap (Days)"),
        make_chart(
            "p2_chart_ret_curve",
            "lineChart",
            16,
            180,
            616,
            254,
            600,
            600,
            "ĐƯỜNG CONG CLASSIC RETENTION (NGÀY 1 - 35)",
            ("fact_retention_curve", "day_n", "Ngày"),
            [("fact_retention_curve", "Classic Retention %", "Classic Retention")],
            show_legend=False,
            show_labels=False,
        ),
        make_chart(
            "p2_chart_first_ret",
            "clusteredColumnChart",
            648,
            180,
            616,
            254,
            700,
            700,
            "NGÀY QUAY LẠI ĐẦU TIÊN (D1 - D10, SAU D7 = 0%)",
            ("fact_retention_curve", "day_label", "Ngày"),
            [("fact_retention_curve", "First Return D1-D10 %", "Tỷ trọng quay lại")],
            show_legend=False,
            show_labels=True,
        ),
        make_chart(
            "p2_chart_yearly",
            "lineChart",
            16,
            446,
            616,
            258,
            800,
            800,
            "ĐỘ ỔN ĐỊNH RETENTION THEO NĂM COHORT (2013 - 2020)",
            ("fact_yearly_cohort", "reg_year", "Năm"),
            [
                ("fact_yearly_cohort", "Yearly Rolling D1+ %", "Rolling D1+"),
                ("fact_yearly_cohort", "Yearly Classic D7 %", "Classic D7"),
                ("fact_yearly_cohort", "Yearly Classic D1 %", "Classic D1"),
            ],
            show_legend=True,
            legend_pos="Top",
            show_labels=False,
        ),
        make_table(
            "p2_table_monthly",
            648,
            446,
            616,
            258,
            900,
            900,
            "HOẠT ĐỘNG & COHORT THEO THÁNG (2019 - 2020)",
            [("dim_month", "ym", "Tháng"), ("dim_month", "period_status", "Kỳ")],
            [
                ("fact_monthly_activity", "Monthly New Regs", "Đăng ký mới"),
                ("fact_monthly_activity", "Peak MAU", "MAU"),
                ("fact_monthly_activity", "Monthly Cohort D7 %", "D7"),
                ("fact_monthly_activity", "Monthly Rolling D1+ %", "Rolling D1+"),
            ],
        ),
    ]
    p2_mob = {
        "p2_banner": {"x": 8, "y": 8, "width": 308, "height": 48, "z": 100, "tabOrder": 100},
        "p2_slicer_year": {"x": 8, "y": 64, "width": 150, "height": 58, "z": 110, "tabOrder": 110},
        "p2_slicer_status": {"x": 166, "y": 64, "width": 150, "height": 58, "z": 120, "tabOrder": 120},
        "p2_kpi_rd1": {"x": 8, "y": 130, "width": 150, "height": 76, "z": 200, "tabOrder": 200},
        "p2_kpi_d1": {"x": 166, "y": 130, "width": 150, "height": 76, "z": 300, "tabOrder": 300},
        "p2_kpi_d0churn": {"x": 8, "y": 214, "width": 150, "height": 76, "z": 400, "tabOrder": 400},
        "p2_kpi_gap": {"x": 166, "y": 214, "width": 150, "height": 76, "z": 500, "tabOrder": 500},
        "p2_chart_ret_curve": {"x": 8, "y": 298, "width": 308, "height": 210, "z": 600, "tabOrder": 600},
        "p2_chart_first_ret": {"x": 8, "y": 516, "width": 308, "height": 210, "z": 700, "tabOrder": 700},
        "p2_chart_yearly": {"x": 8, "y": 734, "width": 308, "height": 210, "z": 800, "tabOrder": 800},
        "p2_table_monthly": {"x": 8, "y": 952, "width": 308, "height": 240, "z": 900, "tabOrder": 900},
    }
    write_page("pageRetention", "Giữ chân & Cohort", p2_visuals, p2_mob)

    return pbi_dir / "GamelyticsGameLog.pbip"


def _parse_tmdl_symbols(tmdl_tables_dir: Path) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    columns: set[tuple[str, str]] = set()
    measures: set[tuple[str, str]] = set()
    for tmdl_file in tmdl_tables_dir.glob("*.tmdl"):
        table_name = tmdl_file.stem
        for line in tmdl_file.read_text(encoding="utf-8").splitlines():
            m_col = re.match(r"^\tcolumn\s+'?([^'=]+?)'?\s*$", line)
            if m_col:
                columns.add((table_name, m_col.group(1).strip()))
                continue
            m_msr = re.match(r"^\tmeasure\s+'([^']+)'\s*=|^\tmeasure\s+([^\s=]+)\s*=", line)
            if m_msr:
                measures.add((table_name, (m_msr.group(1) or m_msr.group(2)).strip()))
    return columns, measures


def _walk_bindings(obj: Any, found_cols: set[tuple[str, str]], found_msrs: set[tuple[str, str]]) -> None:
    if isinstance(obj, dict):
        if "Column" in obj and isinstance(obj["Column"], dict):
            col = obj["Column"]
            entity = col.get("Expression", {}).get("SourceRef", {}).get("Entity")
            prop = col.get("Property")
            if entity and prop:
                found_cols.add((entity, prop))
        if "Measure" in obj and isinstance(obj["Measure"], dict):
            msr = obj["Measure"]
            entity = msr.get("Expression", {}).get("SourceRef", {}).get("Entity")
            prop = msr.get("Property")
            if entity and prop:
                found_msrs.add((entity, prop))
        for v in obj.values():
            _walk_bindings(v, found_cols, found_msrs)
    elif isinstance(obj, list):
        for item in obj:
            _walk_bindings(item, found_cols, found_msrs)


def validate_pbip_project(pbi_dir: Path) -> dict[str, Any]:
    """Kiểm tra toàn bộ JSON schema Microsoft Fabric PBIR/PBIP và liên kết TMDL."""
    tmdl_tables = pbi_dir / "GamelyticsGameLog.SemanticModel" / "definition" / "tables"
    valid_cols, valid_msrs = _parse_tmdl_symbols(tmdl_tables)

    report_dir = pbi_dir / "GamelyticsGameLog.Report"
    json_files: list[Path] = [
        pbi_dir / "GamelyticsGameLog.pbip",
        pbi_dir / "GamelyticsGameLog.SemanticModel" / "definition.pbism",
        report_dir / "definition.pbir",
        report_dir / "definition" / "version.json",
        report_dir / "definition" / "report.json",
        report_dir / "definition" / "pages" / "pages.json",
    ]
    for p in (report_dir / "definition" / "pages").rglob("*.json"):
        if ".pbi" not in p.parts:
            json_files.append(p)

    cache: dict[str, dict[str, Any]] = {}

    def retrieve(uri: str) -> Resource[Any]:
        if uri not in cache:
            req = urllib.request.Request(uri, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                cache[uri] = json.loads(resp.read().decode("utf-8"))
        return Resource.from_contents(cache[uri])

    registry: Registry[Any] = Registry(retrieve=retrieve)
    schema_errors: list[str] = []
    binding_errors: list[str] = []
    checked_visuals = 0

    for jf in json_files:
        data = json.loads(jf.read_text(encoding="utf-8"))
        schema_url = data.get("$schema")
        if not schema_url:
            schema_errors.append(f"{jf}: missing $schema")
            continue
        if schema_url not in cache:
            req = urllib.request.Request(schema_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                cache[schema_url] = json.loads(resp.read().decode("utf-8"))
        schema = cache[schema_url]
        cls = validators.validator_for(schema, default=Draft202012Validator)
        if "$schema" in schema and "draft-07" in schema["$schema"]:
            cls = Draft7Validator
        validator = cls(schema, registry=registry.with_resource(schema_url, Resource.from_contents(schema)))
        for err in validator.iter_errors(data):
            schema_errors.append(f"{jf.name} ({jf.parent.name}): {err.message} at {list(err.path)}")

        if jf.name == "visual.json":
            checked_visuals += 1
            if "$schema" in data.get("visual", {}):
                schema_errors.append(f"{jf}: nested visual.$schema must not exist")
            cols_used: set[tuple[str, str]] = set()
            msrs_used: set[tuple[str, str]] = set()
            _walk_bindings(data, cols_used, msrs_used)
            for c in sorted(cols_used):
                if c not in valid_cols:
                    binding_errors.append(f"{jf}: missing Column {c[0]}[{c[1]}]")
            for m in sorted(msrs_used):
                if m not in valid_msrs:
                    binding_errors.append(f"{jf}: missing Measure {m[0]}[{m[1]}]")

    _ = urljoin
    return {
        "checked_files": len(json_files),
        "checked_visuals": checked_visuals,
        "tmdl_columns_count": len(valid_cols),
        "tmdl_measures_count": len(valid_msrs),
        "schema_errors": schema_errors,
        "binding_errors": binding_errors,
        "passed": len(schema_errors) == 0 and len(binding_errors) == 0,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    pbip = build_pbip_project(root)
    res = validate_pbip_project(pbip.parent)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if not res["passed"]:
        raise SystemExit(1)
