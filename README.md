# INT1405 · Chương 11 — RESTful Order Management & OpenAPI Simulator

[Bài tập lý thuyết](BTLec11/Lect11_BTLyThuyet.docx) · [Mã nguồn](BTLec11/Lab11/) · [Lab Report](BTLec11/reports/Lecture11_Lab_Report.docx) · [Hướng dẫn chi tiết](BTLec11/README.md) · [Vết demo](BTLec11/verification/demo.log) · [Ảnh chạy](BTLec11/verification/powershell.png)

## A. Thông tin học phần và sinh viên

| Nội dung | Thông tin |
|---|---|
| Trường | Học viện Công nghệ Bưu chính Viễn thông - Phân viện Thành phố Hồ Chí Minh |
| Khoa | Công nghệ Thông tin 2 |
| Học phần | INT1405 Hệ thống Phân tán |
| Học kỳ và nhóm lớp | Học kỳ 1, năm học 2026–2027 · Nhóm 2 |
| Họ và tên | Lương Thị Như Huỳnh |
| Mã sinh viên | N23DCCN096 |
| Email trường | n23dccn096@student.ptithcm.edu.vn |

## B. Bài tập chương 11

Xây dựng dịch vụ đơn hàng với tài nguyên HTTP, liên kết thao tác theo trạng thái và xác thực Bearer JWT. Kiểm tra hợp đồng OpenAPI 3.0 với API đang chạy.

### Yêu cầu được giao

> Richardson Level 2+ REST service (/api/v1/orders) with HTTP status codes, HATEOAS _links, JWT auth, and OpenAPI 3.0 YAML.

> REST service code, OpenAPI 3.0 YAML spec, HTTP execution trace log.

**Công nghệ theo đề** — Python (Flask/FastAPI), Java (Spring Boot), or Go (Gin).

HTTP Client → Uvicorn và FastAPI → dịch vụ đơn hàng → SQLite. app/routes/orders.py nhận yêu cầu trên /api/v1/orders và tài nguyên con. app/auth/jwt_auth.py kiểm tra chữ ký, thời hạn, bên phát hành và đối tượng nhận token. JWT thiếu hoặc sai bị từ chối với 401. app/services/orders.py kiểm tra nghiệp vụ và lưu dữ liệu.

[Hợp đồng OpenAPI 3.0.3](BTLec11/openapi.yaml) khai báo Bearer JWT cho cả tám thao tác. Dịch vụ kiểm tra trạng thái đơn hàng trước khi thực thi hành động và trả các liên kết phù hợp trong _links.

### Cài đặt trên Windows

Dùng Python 3.11 trở lên và PowerShell. Các lệnh đã được thử với Python 3.14.3. Cài các gói từ requirements.txt trong môi trường ảo riêng.

Tải mã nguồn bằng Git và chuyển vào thư mục gốc của repo. Nếu đã giải nén mã nguồn, mở PowerShell tại thư mục chứa README này và bỏ qua khối đầu.

~~~powershell
git clone https://github.com/moseking/int1405-lab-11.git
Set-Location .\int1405-lab-11
~~~

Từ thư mục gốc của repo, chạy lần lượt các khối sau trong cùng cửa sổ PowerShell.

~~~powershell
Set-Location -LiteralPath .\BTLec11\Lab11
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

### Chạy chương trình

~~~powershell
.\.venv\Scripts\python.exe -B -m tools.export_contract --check
.\.venv\Scripts\python.exe -B -m tools.demo --logs run
~~~

### Chạy demo trên PowerShell

Trong phiên PowerShell ở ảnh dưới, `python` trỏ tới trình thông dịch của môi trường ảo. Các lệnh phía trên dùng đường dẫn đầy đủ tới trình thông dịch này.

![Kiểm tra OpenAPI, JWT và chuyển trạng thái đơn hàng trên PowerShell](BTLec11/verification/powershell.png)

Kiểm tra 401 khi thiếu JWT, chuyển PENDING sang PAID, thay đổi liên kết và trả 409 khi xóa đơn đã trả tiền.

[Giao diện Swagger UI](BTLec11/Lab11/screenshots/swagger-ui.png) · [Kết quả kiểm tra hợp đồng](BTLec11/verification/schema.log)

### Kiểm thử

~~~powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/unit -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/integration -v
~~~

Bộ kiểm thử có **37/37 ca đạt**. [Kiểm thử đơn vị](BTLec11/verification/unit.log) · [Kiểm thử tích hợp](BTLec11/verification/integration.log)

### Tiêu chí và minh chứng

| Tiêu chí | Trọng số | Yêu cầu của đề | Bằng chứng |
|---|---:|---|---|
| RESTful Resource Design & HTTP Verb Semantics | 35% | Maps GET, POST, PUT, DELETE on /api/v1/orders with proper 2xx/4xx status codes. | POST trả 201. Bộ HTTP kiểm tra GET, PUT, DELETE, payload sai và tài nguyên thiếu. |
| HATEOAS Hypermedia Links & State Transitions | 25% | Embeds _links in responses for valid order transitions (Pay, Cancel, Ship). | Đơn 102 cho phép pay, cancel. Sau khi trả tiền, liên kết ship xuất hiện và hai liên kết cũ biến mất. |
| JWT Authentication Filter & Error Handling | 25% | Validates Bearer JWT tokens and enforces 401/409 conflict handling. | GET thiếu token trả 401. Xóa đơn PAID trả 409, đọc lại vẫn là PAID. |
| OpenAPI 3.0 Contract Specification & Documentation | 15% | Exports valid OpenAPI 3.0 YAML contract and clear API documentation. | OpenAPI 3.0.3 hợp lệ và khớp dịch vụ. Năm đường dẫn mô tả tám thao tác có Bearer. |

### Giới hạn

Mô hình kiểm tra xác thực và chuyển trạng thái trên HTTP loopback. Các token hợp lệ có cùng quyền. Thanh toán và giao hàng chỉ thay đổi trạng thái trong SQLite. Chưa tích hợp nhà cung cấp bên ngoài.
