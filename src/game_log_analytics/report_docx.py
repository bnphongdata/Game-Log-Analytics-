"""Tạo báo cáo Word (.docx) phân tích Log Hoạt Động & Retention cho Game Log Analytics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

NAVY = RGBColor(30, 58, 95)
TEAL = RGBColor(15, 118, 110)
DARK_TEXT = RGBColor(15, 23, 42)
MUTED_TEXT = RGBColor(100, 116, 139)


def _fmt_vi(val: float, decimals: int = 2) -> str:
    return f"{val:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _set_cell_bg(cell: Any, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell: Any, top: int = 75, bottom: int = 75, left: int = 105, right: int = 105) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _add_styled_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"

    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        _set_cell_bg(cell, "1E3A5F")
        _set_cell_margins(cell)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(h)
        run.bold = True
        run.font.size = Pt(9.2)
        run.font.color.rgb = RGBColor(255, 255, 255)

    for i, row_vals in enumerate(rows):
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row_vals):
            cell = table.rows[i + 1].cells[j]
            _set_cell_bg(cell, bg)
            _set_cell_margins(cell)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(val)
            run.font.size = Pt(9.2)
            run.font.color.rgb = DARK_TEXT
            if j == 0:
                run.bold = True

    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def _add_heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        run.font.name = "Calibri"
        run.font.color.rgb = NAVY if level == 1 else DARK_TEXT
    p.paragraph_format.space_before = Pt(10 if level == 1 else 6)
    p.paragraph_format.space_after = Pt(4)


def _add_callout(doc: Document, title: str, body: str, bg_hex: str = "F0FDFA", accent: RGBColor = TEAL) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.rows[0].cells[0]
    _set_cell_bg(cell, bg_hex)
    _set_cell_margins(cell, top=110, bottom=110, left=145, right=145)
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3)
    rt = p.add_run(title + "\n")
    rt.bold = True
    rt.font.size = Pt(10.5)
    rt.font.color.rgb = accent
    rb = p.add_run(body)
    rb.font.size = Pt(9.8)
    rb.font.color.rgb = DARK_TEXT
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def _add_figure(doc: Document, img_path: Path, caption: str) -> None:
    if not img_path.exists():
        return
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(4)
    p_img.paragraph_format.space_after = Pt(2)
    p_img.add_run().add_picture(str(img_path), width=Inches(6.45))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_after = Pt(8)
    rc = p_cap.add_run(caption)
    rc.italic = True
    rc.font.size = Pt(8.8)
    rc.font.color.rgb = MUTED_TEXT


def build_vietnamese_docx(summary: dict[str, Any], figures_dir: Path, out_path: Path) -> Path:
    """Xuất báo cáo Word tiếng Việt đọc trực tiếp từ metrics_summary.json."""
    doc = Document()
    doc.core_properties.author = "Bùi Nhất Phong (bnphongdata)"
    doc.core_properties.title = "Báo Cáo Phân Tích Cohort Retention & Mức Độ Gắn Kết — Game Log Analytics"

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.2)
    normal.font.color.rgb = DARK_TEXT

    for section in doc.sections:
        section.top_margin = Inches(0.72)
        section.bottom_margin = Inches(0.72)
        section.left_margin = Inches(0.78)
        section.right_margin = Inches(0.78)
        hr = section.header.paragraphs[0]
        hr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r_h = hr.add_run("Game Log Analytics | Cohort Retention & Engagement | Bùi Nhất Phong")
        r_h.font.size = Pt(8.5)
        r_h.font.color.rgb = MUTED_TEXT

        fr = section.footer.paragraphs[0]
        fr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_f = fr.add_run("Bùi Nhất Phong (bnphongdata)")
        r_f.font.size = Pt(8.5)
        r_f.font.color.rgb = MUTED_TEXT

    audit = summary["data_audit"]
    ab_chk = summary["ab_scope_check"]
    cls_m = summary["retention"]["classic_milestones"]
    rol_m = summary["retention"]["rolling_milestones"]
    fr = summary["first_return"]
    eng = summary["engagement"]
    tiers = {t["engagement_tier"]: t for t in eng["tiers"]}
    monthly_full = [m for m in summary["monthly_activity"] if not m["is_partial_month"]]
    aug20 = monthly_full[-1]
    jan19 = monthly_full[0]

    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_after = Pt(2)
    rt = p_title.add_run("PHÂN TÍCH COHORT RETENTION & HÀNH VI ĐĂNG NHẬP NGƯỜI CHƠI GAME")
    rt.bold = True
    rt.font.size = Pt(14.0)
    rt.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(9)
    rs = p_sub.add_run(
        f"Quy mô: {_fmt_vi(audit['reg_rows'], 0)} người chơi & {_fmt_vi(audit['auth_rows'], 0)} lượt đăng nhập "
        f"({audit['min_date_utc']} đến {audit['max_date_utc']})  |  Tác giả: Bùi Nhất Phong"
    )
    rs.font.size = Pt(9.5)
    rs.font.color.rgb = MUTED_TEXT

    # 1. Tóm tắt kết quả
    _add_heading(doc, "1. Tóm Tắt Kết Quả & Khuyến Nghị", level=1)
    _add_callout(
        doc,
        "TÓM TẮT: 76,16% NGƯỜI CHƠI CHỈ ĐĂNG NHẬP NGÀY ĐẦU; NHÓM QUAY LẠI TẬP TRUNG Ở D2-D7",
        (
            f"Classic D1 đạt {_fmt_vi(cls_m['d1']['classic_retention_pct'], 2)}%, thấp hơn D6 "
            f"({_fmt_vi(cls_m['d6']['classic_retention_pct'], 2)}%) do người chơi quay lại cách nhau trung bình "
            f"{_fmt_vi(eng['avg_gap_days'], 1)} ngày. Tính theo Rolling Retention D1+, tỷ lệ quay lại đạt "
            f"{_fmt_vi(rol_m['d1']['rolling_retention_pct'], 2)}%.\n\n"
            f"100% người chơi quay lại đều đăng nhập lần thứ hai trong 7 ngày đầu (sau D7 bằng 0). "
            f"Nhóm chơi từ 100 ngày trở lên chiếm {_fmt_vi(tiers['100_plus_power']['user_share_pct'], 2)}% người dùng "
            f"nhưng đóng góp {_fmt_vi(tiers['100_plus_power']['login_share_pct'], 2)}% tổng lượt đăng nhập."
        ),
    )

    # 2. Chất lượng dữ liệu & Tách phạm vi ab_test.csv
    _add_heading(doc, "2. Kiểm Tra Dữ Liệu & Tách Phạm Vi ab_test.csv", level=1)
    doc.add_paragraph(
        f"Hai bảng reg_data.csv ({_fmt_vi(audit['reg_rows'], 0)} người chơi) và auth_data.csv "
        f"({_fmt_vi(audit['auth_rows'], 0)} lượt đăng nhập) khớp 100%: không có giá trị trống, không có đăng nhập "
        f"trước ngày đăng ký và mỗi dòng là 1 ngày đăng nhập duy nhất của một người chơi.\n\n"
        f"Tệp ab_test.csv ({_fmt_vi(ab_chk['ab_rows'], 0)} dòng) chỉ trùng dải số ID 1..404.770 ở tỷ lệ "
        f"{_fmt_vi(ab_chk['matched_pct'], 1)}%, nhưng ngày đăng ký rải từ 1998 đến 2019 và tỷ lệ giữ chân giữa "
        f"nhóm A/B không khác biệt. Dự án tách riêng tệp này để không ghép nhầm hai tập dữ liệu độc lập."
    )

    # 3. Phân tích Cohort Retention
    _add_heading(doc, "3. Đường Cong Retention & Thời Điểm Quay Lại", level=1)
    _add_styled_table(
        doc,
        ["Mốc ngày", "Số user đủ điều kiện", "Classic Retention (95% CI)", "Rolling Retention (95% CI)"],
        [
            [
                m.upper(),
                _fmt_vi(cls_m[m]["eligible_users"], 0),
                f"{_fmt_vi(cls_m[m]['classic_retention_pct'], 2)}% [{_fmt_vi(cls_m[m]['ci_low_pct'], 2)}%; {_fmt_vi(cls_m[m]['ci_high_pct'], 2)}%]",
                f"{_fmt_vi(rol_m[m]['rolling_retention_pct'], 2)}% [{_fmt_vi(rol_m[m]['ci_low_pct'], 2)}%; {_fmt_vi(rol_m[m]['ci_high_pct'], 2)}%]",
            ]
            for m in ["d1", "d3", "d6", "d7", "d14", "d30"]
        ],
    )
    doc.add_paragraph(
        f"Các chỉ số được tính trên nhóm cohort đã đủ ngày tuổi tới {audit['max_date_utc']}. "
        f"Trong nhóm quay lại, {_fmt_vi(fr['d2_7_share_of_returning_pct'], 2)}% đăng nhập lại lần đầu vào khoảng D2-D7 "
        f"(cao nhất ở D6); sau D7 không ghi nhận thêm trường hợp nào."
    )
    _add_figure(
        doc,
        figures_dir / "fig1_retention_curve.png",
        "Hình 1: Đường cong Classic Retention D1-D35 và đối chiếu Rolling Retention.",
    )
    _add_figure(
        doc,
        figures_dir / "fig2_first_return_and_tiers.png",
        "Hình 2: Ngày quay lại đầu tiên D1-D7 và cơ cấu lưu lượng theo 4 nhóm người chơi.",
    )

    # 4. Tần suất hoạt động & Tăng trưởng DAU/MAU
    _add_heading(doc, "4. Mức Độ Gắn Kết & Xu Hướng DAU/MAU", level=1)
    doc.add_paragraph(
        f"Số lượt đăng nhập lệch phải rõ: trung bình {_fmt_vi(eng['mean_logins'], 2)} lần nhưng trung vị là "
        f"{_fmt_vi(eng['median_logins'], 0)} (P99 = {_fmt_vi(eng['p99_logins'], 0)}). Top 5% người chơi chiếm "
        f"{_fmt_vi(eng['top5_pct_share'], 2)}% tổng lưu lượng."
    )
    tier_names = {
        "1_day_only": "1 ngày (Rời bỏ sau D0)",
        "2_to_9_casual": "2 - 9 ngày (Ngắn hạn)",
        "10_to_99_core": "10 - 99 ngày (Trung bình)",
        "100_plus_power": "100+ ngày (Cốt lõi)",
    }
    _add_styled_table(
        doc,
        ["Nhóm gắn kết", "Số người chơi", "Tỷ trọng user", "Tổng lượt đăng nhập", "Tỷ trọng lưu lượng", "Trung vị vòng đời (ngày)"],
        [
            [
                tier_names[k],
                _fmt_vi(tiers[k]["users"], 0),
                f"{_fmt_vi(tiers[k]['user_share_pct'], 2)}%",
                _fmt_vi(tiers[k]["total_logins"], 0),
                f"{_fmt_vi(tiers[k]['login_share_pct'], 2)}%",
                _fmt_vi(tiers[k]["median_lifespan_days"], 1),
            ]
            for k in ["1_day_only", "2_to_9_casual", "10_to_99_core", "100_plus_power"]
        ],
    )
    sep20 = summary["monthly_activity"][-1]
    doc.add_paragraph(
        f"Từ 01/2019 đến 08/2020, MAU tăng từ {_fmt_vi(jan19['mau'], 0)} lên {_fmt_vi(aug20['mau'], 0)}, "
        f"còn Stickiness DAU/MAU giữ quanh 15% và Retention đi ngang từ 2013 đến 2020. "
        f"Tháng 2020-09 có MAU ({_fmt_vi(sep20['mau'], 0)}) và Rolling D1+ ({_fmt_vi(sep20['cohort_rolling_d1_pct'], 2)}%) "
        f"thấp hơn do dữ liệu kết thúc ngày 23/09, chưa đủ cửa sổ 7 ngày cho người đăng ký cuối tháng."
    )
    _add_figure(
        doc,
        figures_dir / "fig3_monthly_growth_and_stickiness.png",
        "Hình 3: MAU, DAU, đăng ký mới và Stickiness từ 01/2019 đến 09/2020.",
    )
    _add_figure(
        doc,
        figures_dir / "fig4_cohort_stability_over_years.png",
        "Hình 4: Classic và Rolling Retention theo năm đăng ký 2013-2020.",
    )

    # 5. Giới hạn & Hành động đề xuất
    _add_heading(doc, "5. Giới Hạn Dữ Liệu & Đề Xuất Tiếp Theo", level=1)
    doc.add_paragraph(
        "Dữ liệu hiện tại chỉ có mốc đăng ký và ngày đăng nhập (chưa có nền tảng, quốc gia hay sự kiện màn chơi), "
        "nên mới xác định được thời điểm quay lại D2-D6 chứ chưa đủ căn cứ kết luận nguyên nhân rời bỏ sau Ngày 0. Đề xuất:"
    )
    for item in [
        "1. Thiết lập chuỗi nhắc quay lại (push notification / thưởng đăng nhập) trong khoảng D2-D6 trước mốc D7.",
        "2. Theo dõi song song Rolling D1+ và Classic D1 để không đánh giá sai nhịp quay lại của người chơi.",
        "3. Bổ sung trường platform, country, media_source và level_id để phân tích nguyên nhân rời bỏ Ngày 0.",
    ]:
        p = doc.add_paragraph(item)
        p.paragraph_format.space_after = Pt(3)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        doc.save(out_path)
        return out_path
    except PermissionError:
        alt = out_path.with_name(out_path.stem + "_v2" + out_path.suffix)
        doc.save(alt)
        return alt


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    data = json.loads((root / "reports" / "outputs" / "metrics_summary.json").read_text(encoding="utf-8"))
    saved = build_vietnamese_docx(
        data,
        root / "reports" / "figures",
        root / "reports" / "Bao_Cao_Phan_Tich_Game_Log_Retention_VI.docx",
    )
    print(f"Saved report: {saved}")
