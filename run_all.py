"""Script chạy toàn bộ pipeline DuckDB, xuất 4 biểu đồ PNG và báo cáo Word."""

from __future__ import annotations

from pathlib import Path

from game_log_analytics.analysis import run_analysis
from game_log_analytics.charts import generate_all_charts
from game_log_analytics.report_docx import build_vietnamese_docx


def main() -> None:
    root = Path(__file__).resolve().parent
    outputs_dir = root / "reports" / "outputs"
    figures_dir = root / "reports" / "figures"

    summary = run_analysis(root, outputs_dir)
    charts = generate_all_charts(summary, figures_dir)
    docx_path = build_vietnamese_docx(
        summary,
        figures_dir,
        root / "reports" / "Bao_Cao_Phan_Tich_Game_Log_Retention_VI.docx",
    )

    print("Hoàn tất:")
    print(f" - {outputs_dir / 'metrics_summary.json'}")
    for c in charts:
        print(f" - {c}")
    print(f" - {docx_path}")


if __name__ == "__main__":
    main()
