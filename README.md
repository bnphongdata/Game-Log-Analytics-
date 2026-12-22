# Game Log Analytics — Phân Tích Retention & Hoạt Động Người Chơi

Phân tích hành vi đăng nhập và tỷ lệ giữ chân trên `1.000.000` người chơi (`reg_data.csv`, `auth_data.csv`) bằng DuckDB SQL, Python và Power BI.

**Tác giả:** Bùi Nhất Phong (`bnphongdata`)

## Tóm tắt kết quả

1. **Classic D1 (`2,01%`) đánh giá thấp khả năng quay lại:** Với khoảng cách đăng nhập trung bình `4,00` ngày/lần, Classic Retention tăng dần tới đỉnh D6 (`6,88%`) rồi giảm dần. Tính gộp mọi người quay lại từ ngày 1 trở đi và lọc **độ chín 7 ngày** để tránh cắt cụt bên phải (*right-censoring*, do người quay lại có thể xuất hiện tới D7), **Rolling D1+** đạt **`23,99%`** (tháng `2020-09` đạt `24,39%` và cả năm `2020` đạt `23,98%`, không còn sụt ảo do thiếu cửa sổ quan sát).
2. **Dấu hiệu dữ liệu mô phỏng rõ rệt ở `first_return_day`:** Trong `238.378` người chơi quay lại, phân bố ngày quay lại đầu tiên phẳng đều ở `D2–D6` (`16,50%–16,84%`/ngày), `D1` và `D7` đúng bằng một nửa (`8,42%` và `8,27%`), và **`0` người quay lại lần đầu sau ngày 7** (`76,16%` chỉ chơi đúng Ngày 0). Đây là đặc trưng của bộ sinh dữ liệu giả lập nên kết quả dùng để minh họa phương pháp đo cohort & phản biện dữ liệu, không suy diễn thành hành vi game thực tế.
3. **Lưu lượng tập trung ở nhóm chơi dài ngày:** Nhóm đăng nhập `100+` ngày chỉ chiếm `2,61%` tổng người chơi nhưng tạo ra `68,32%` tổng lượt đăng nhập.
4. **Tăng trưởng đến từ người chơi mới, biến động Stickiness do độ dài tháng:** Giai đoạn `01/2019–08/2020`, MAU tăng từ `38.610` lên `100.036` trong khi tỷ lệ giữ chân qua các năm gần như đi ngang. Stickiness dao động nhẹ quanh `15%` chủ yếu theo số ngày lịch: tháng `31` ngày khoảng `14,84%–14,92%`, tháng `30` ngày khoảng `15,07%–15,12%`, tháng `29` ngày (`2020-02`) `15,31%` và tháng `28` ngày (`2019-02`) `15,56%`. Riêng tháng `2020-09` mới thu thập `23/30` ngày nên được cờ động `is_partial_month` tách riêng khi so sánh xu hướng.
5. **Tách riêng `ab_test.csv` để tránh false-join:** Dù trùng `90,06%` dải số nguyên `1..404.770` với `reg_data.uid`, ngày đăng ký của các ID trùng rải từ `1998–2019` và kiểm định hai tỷ lệ (two-proportion z-test) cho thấy nhóm A/B không khác biệt có ý nghĩa thống kê (`D1`: `2,033%` vs `1,992%`, `z = 0,88`, `p = 0,3771`; `D7`: `5,908%` vs `5,941%`, `z = -0,42`, `p = 0,6739`). Vì vậy tệp này được kết luận là dữ liệu thử nghiệm độc lập, ngoài phạm vi phân tích của repository này.

## Chỉ số chính

| Chỉ số | Giá trị | Ghi chú |
|---|---:|---|
| Người chơi (`reg_data.csv`) | `1.000.000` | Từ `1998-11-18` đến `2020-09-23` |
| Lượt đăng nhập (`auth_data.csv`) | `9.601.013` | `0` bản ghi lỗi, `1` dòng/ngày/người |
| Chỉ chơi Ngày 0 (`1` ngày) | `761.622` (`76,16%`) | |
| Classic Retention (`D1` / `D6` / `D7` / `D30`) | `2,01%` / `6,88%` / `5,88%` / `2,83%` | Đã lọc độ chín theo từng mốc |
| Rolling Retention (`D1+` / `D7+` / `D30+`) | `23,99%` / `21,56%` / `10,72%` | Đã lọc độ chín tối thiểu `7` ngày cho `D1+` |
| Nhóm `100+` ngày | `26.147` (`2,61%`) | Tạo `68,32%` tổng lượt đăng nhập |
| Tháng đủ cao nhất (`2020-08`) | `100.036` MAU / `14.893` DAU | Stickiness `14,89%` |

## Biểu đồ phân tích

![Đường cong Classic Retention D1-D35 và đối chiếu Rolling Retention](reports/figures/fig1_retention_curve.png)

![Phân bố ngày quay lại đầu tiên và mức độ tập trung lượt đăng nhập](reports/figures/fig2_first_return_and_tiers.png)

![Tăng trưởng DAU, MAU và Stickiness theo tháng 2019-2020](reports/figures/fig3_monthly_growth_and_stickiness.png)

![Độ ổn định của Classic và Rolling Retention theo năm 2013-2020](reports/figures/fig4_cohort_stability_over_years.png)

## Phạm vi, hạn chế & dữ liệu nguồn

- **Hạn chế phân tích:** Dữ liệu gốc chỉ có mã người chơi và dấu thời gian đăng ký/đăng nhập (thiếu nền tảng, quốc gia, kênh marketing, thời lượng phiên, doanh thu gắn với user). Vì vậy báo cáo dừng ở mức **mô tả & kiểm định dữ liệu**, chưa thể trả lời nguyên nhân nhân quả của việc `76,16%` người chơi rời bỏ sau Ngày 0.
- **Lưu trữ CSV:** Các tệp CSV gốc (`reg_data.csv` ~18 MB, `auth_data.csv` ~170 MB, `ab_test.csv` ~5 MB — phân tách bằng `;`, thuộc bộ dữ liệu công khai *Gamelytics: Mobile Analytics*) được loại qua `.gitignore` do vượt giới hạn dung lượng GitHub. Các bảng tổng hợp Gold (`bi/powerbi_project/data/*.csv`, < 5 KB) được giữ lại để mở trực tiếp Power BI và chạy kiểm thử CI mà không cần tệp thô.

## Dashboard Power BI

Mô hình 5 bảng Gold tổng hợp (< 5 KB) tại [bi/powerbi_project/GamelyticsGameLog.pbip](bi/powerbi_project/GamelyticsGameLog.pbip) gồm 2 trang (*Tổng quan & Tăng trưởng*, *Giữ chân & Cohort*) kèm cấu hình Mobile tích hợp (22 visual + 22 bố cục Mobile, được kiểm tra tự động schema & binding TMDL trong `pytest`).
- Mọi measure tỷ lệ giữ chân (`Monthly Cohort D7 %`, `Monthly Rolling D1+ %`, `Classic Retention %`, `Yearly ... %`) đều tính **có trọng số** theo `DIVIDE(SUM(retained), SUM(eligible), 0)` thay vì `AVERAGE` của phần trăm.
- Ba bảng `fact_retention_curve`, `fact_engagement_tiers` và `fact_yearly_cohort` cố ý tách rời (disconnected) khỏi `dim_month` vì khác độ mịn dữ liệu (grain). Khi mở `.pbip` trên máy khác, cần cập nhật parameter `DataFolder` trong Power Query trỏ tới thư mục `bi/powerbi_project/data`.

Ảnh minh họa bên dưới là trang 1 (*Tổng quan & Tăng trưởng*):

![Dashboard Power BI - Trang 1: Tổng quan tăng trưởng và mức độ gắn kết](reports/figures/powerbi_overview.png)

## Tài liệu, Dashboard & Mã nguồn

- **Dashboard Power BI:** [bi/powerbi_project/GamelyticsGameLog.pbip](bi/powerbi_project/GamelyticsGameLog.pbip)
- **Báo cáo Word:** [reports/Bao_Cao_Phan_Tich_Game_Log_Retention_VI.docx](reports/Bao_Cao_Phan_Tich_Game_Log_Retention_VI.docx)
- **SQL (DuckDB):** [sql/01_audit_and_overlap.sql](sql/01_audit_and_overlap.sql), [sql/02_cohort_retention.sql](sql/02_cohort_retention.sql), [sql/03_engagement_and_dau.sql](sql/03_engagement_and_dau.sql)
- **Từ điển dữ liệu & dấu hiệu mô phỏng:** [docs/data_dictionary.md](docs/data_dictionary.md)
- **Mã nguồn & kiểm thử:** [src/game_log_analytics/](src/game_log_analytics/), [tests/test_pipeline.py](tests/test_pipeline.py)
- **CI (GitHub Actions):** [.github/workflows/ci.yml](.github/workflows/ci.yml) — tự động chạy `ruff check .` và `pytest -v` khi push/PR vào `main`.

## Chạy lại dự án

1. Cài dependencies:
   ```bash
   uv sync --dev
   ```
2. Đặt 3 tệp CSV gốc (`reg_data.csv`, `auth_data.csv`, `ab_test.csv`, phân tách bằng dấu `;`) vào thư mục gốc repository nếu muốn chạy lại pipeline đầy đủ.
3. Chạy pipeline, kiểm tra chất lượng mã & kiểm thử:
   ```bash
   uv run python run_all.py
   uv run python -m game_log_analytics.powerbi
   uv run ruff check .
   uv run pytest -v
   ```
   *(Nếu không có CSV thô, `pytest` vẫn chạy kiểm tra logic tính toán, tính toàn vẹn `metrics_summary.json` và đối chiếu binding Power BI; riêng test đếm dòng CSV gốc sẽ tự skip.)*

Giấy phép: [MIT License](LICENSE)
