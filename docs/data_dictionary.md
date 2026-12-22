# Từ Điển Dữ Liệu (`Game Log Analytics Dataset`)

Thư mục dữ liệu gốc gồm 3 tệp CSV phân tách bằng dấu `;`, trong đó **hai bảng log người chơi** (`reg_data.csv` và `auth_data.csv`) liên kết trực tiếp 1–nhiều theo `uid`, còn `ab_test.csv` là tập dữ liệu thử nghiệm giá riêng biệt không có khóa ngoại liên kết với log đăng nhập.

## 1. Bảng `reg_data.csv` — Hồ sơ đăng ký (`1.000.000` người chơi)

| Cột | Kiểu | Khóa | Mô tả | Ghi chú kiểm tra |
|---|---|---|---|---|
| `reg_ts` | `int64` | | Unix timestamp thời điểm đăng ký (giây UTC) | Từ `1998-11-18` đến `2020-09-23`, không có NULL |
| `uid` | `int64` | PK | Mã định danh người chơi duy nhất | `1.000.000` ID duy nhất từ `1` đến `1.110.622` |

## 2. Bảng `auth_data.csv` — Lịch sử đăng nhập (`9.601.013` bản ghi)

| Cột | Kiểu | Khóa | Mô tả | Ghi chú kiểm tra |
|---|---|---|---|---|
| `auth_ts` | `int64` | PK (gộp) | Unix timestamp thời điểm đăng nhập (giây UTC) | Không có bản ghi trước `reg_ts`; `1.000.000` bản ghi Day 0 khớp đúng `reg_ts` |
| `uid` | `int64` | FK (`reg_data.uid`), PK (gộp) | Mã người chơi thực hiện đăng nhập | Mỗi bản ghi tương ứng đúng 1 ngày đăng nhập duy nhất của `uid` (`9.601.013` cặp `(uid, ngày UTC)`) |

## 3. Tệp `ab_test.csv` — Phạm vi tách riêng (`404.770` dòng)

| Cột | Kiểu | Khóa | Mô tả | Lý do không JOIN với bảng log |
|---|---|---|---|---|
| `user_id` | `int64` | PK (nội bộ `ab_test`) | Mã số tuần tự `1..404.770` | Trùng `90,06%` dải số nguyên `1..1.110.622` của `reg_data.uid` do trùng khớp đánh số tự nhiên; ngày đăng ký trải dài `1998–2019` và tỷ lệ giữ chân giữa nhóm A, B, người trả phí không khác biệt |
| `revenue` | `int64` | | Doanh thu IAP quy ước | Thuộc bài toán định giá riêng — **ngoài phạm vi repository này** |
| `testgroup` | `string` | | Nhóm `a` / `b` | Không tương ứng với sự kiện trong `auth_data.csv` |

## 4. Biến Dẫn Xuất Chính Trong SQL/Python

- `reg_date`, `auth_date`: Ngày lịch UTC suy ra từ `reg_ts` và `auth_ts`.
- `day_n`: Khoảng cách ngày từ khi đăng ký (`auth_date - reg_date >= 0`).
- `first_return_day`: Ngày đăng nhập tiếp theo sớm nhất sau Ngày 0 (`MIN(day_n)` với `day_n >= 1`).
- `engagement_tier`: Phân nhóm theo tổng số ngày đăng nhập (`1_day_only`, `2_to_9_casual`, `10_to_99_core`, `100_plus_power`).
- `is_partial_month`: Cờ tính động so sánh `days_observed` với tổng số ngày thực tế của tháng theo lịch (xử lý cả năm nhuận `2020-02` = 29 ngày; đánh dấu `2020-09` = 23/30 ngày).
- **Cửa sổ độ chín (Maturity Window) cho Rolling D1+:** Vì `first_return_day` trong dữ liệu này có thể lên tới D7, mọi chỉ số `Rolling D1+` đều lọc `reg_date <= max_date - INTERVAL 7 DAY` để tránh *right-censoring* (tránh làm tụt ảo tháng `2020-09` và năm `2020`).
- **Đề xuất mở rộng tracking:** Cần bổ sung `platform` (`iOS`/`Android`), `country`, `media_source` (`Organic`/`Paid`), `session_duration` và `level_reached` để giải thích nguyên nhân `76,16%` người chơi rời bỏ sau Ngày 0.

## 5. Dấu Hiệu Dữ Liệu Mô Phỏng (Synthetic Data Footprint)

Khi kiểm tra phân bố, dữ liệu thể hiện rõ quy luật sinh tự động nên cần thận trọng khi suy rộng sang sản phẩm thực tế:
- `first_return_day` phẳng bất thường trong `D2–D6` (`39.323`–`40.149` người/ngày, tức `16,50%`–`16,84%`/ngày), trong khi `D1` (`20.071`, `8,42%`) và `D7` (`19.703`, `8,27%`) đúng bằng một nửa.
- `after_d7_count = 0` tuyệt đối trên `238.378` người chơi quay lại; không có trường hợp nào nghỉ hơn 7 ngày rồi mới quay lại lần đầu.
- Khoảng cách trung bình giữa các lần đăng nhập (`avg_gap_days = 4,00`, `median_gap_days = 3,99`) và tỷ lệ giữ chân qua các năm `2013–2020` gần như không biến động theo mùa vụ hay cập nhật sản phẩm.
