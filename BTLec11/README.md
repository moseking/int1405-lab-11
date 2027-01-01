# Lecture 11 – Distributed Web Services & SOA

**Midterm · Lab 11**

[Lab Report theo rubric](reports/Lecture11_Lab_Report.docx) · [Vết chạy](verification/demo.log) · [Ảnh PowerShell](verification/powershell.png)

Xây dựng dịch vụ đơn hàng với tài nguyên HTTP, liên kết thao tác theo trạng thái và xác thực Bearer JWT. Kiểm tra hợp đồng OpenAPI 3.0 với API đang chạy.

HTTP Client → Uvicorn và FastAPI → dịch vụ đơn hàng → SQLite. app/routes/orders.py nhận yêu cầu trên /api/v1/orders và tài nguyên con. app/auth/jwt_auth.py kiểm tra chữ ký, thời hạn, bên phát hành và đối tượng nhận token. JWT thiếu hoặc sai bị từ chối với 401. app/services/orders.py kiểm tra nghiệp vụ và lưu dữ liệu.

[Kiểm tra hợp đồng](verification/schema.log) dùng validator và so sánh với API khởi chạy từ mã hiện hành. [Hợp đồng YAML](openapi.yaml) khai báo xác thực Bearer cho tám thao tác.

## Chạy nhanh và kiểm tra

Mở PowerShell mới tại thư mục BTLec11. Dùng Python 3.11 trở lên. Hai lệnh tạo môi trường và cài gói chỉ cần chạy lần đầu.

~~~powershell
Set-Location .\Lab11
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -m tools.export_contract --check
.\.venv\Scripts\python.exe -B -m tools.demo --logs run
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/unit -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests/integration -v
~~~

**Kết quả đã kiểm tra** trên Windows 11 với Python 3.14.3 là 37/37 ca đạt. Xem [đơn vị](verification/unit.log) và [tích hợp](verification/integration.log).

- **REST (35%)** — POST trả 201. Bộ HTTP kiểm tra GET, PUT, DELETE, payload sai và tài nguyên thiếu.
- **HATEOAS (25%)** — Đơn 102 cho phép pay, cancel. Sau khi trả tiền, liên kết ship xuất hiện và hai liên kết cũ biến mất.
- **JWT và lỗi (25%)** — GET thiếu token trả 401. Xóa đơn PAID trả 409, đọc lại vẫn là PAID.
- **Hợp đồng (15%)** — OpenAPI 3.0.3 hợp lệ và khớp dịch vụ. Năm đường dẫn mô tả tám thao tác có Bearer.

## Giới hạn của demo

Mô hình kiểm tra xác thực và chuyển trạng thái trên HTTP loopback. Các token hợp lệ có cùng quyền. Thanh toán và giao hàng chỉ thay đổi trạng thái trong SQLite. Chưa tích hợp nhà cung cấp bên ngoài.

Các ví dụ bên dưới dùng cửa sổ PowerShell mới tại thư mục được chỉ định. Thư mục verification lưu lần chạy theo bảng chấm. Các log cũ được giữ để đối chiếu.

Lab 11, **RESTful Order Management Service & OpenAPI Contract Simulator**, triển khai một dịch vụ FastAPI trên TCP loopback. SQLite lưu đơn hàng, dependency xác thực JWT Bearer trước thao tác nghiệp vụ và phản hồi cung cấp các liên kết HATEOAS. Nguồn đề là slide 38, còn trace và rubric nằm ở slide 39 của Lecture 11.

## Cấu trúc

| Đường dẫn | Vai trò |
| --- | --- |
| Lab11/app/routes, models, schemas | Tài nguyên HTTP, trạng thái nghiệp vụ và biểu diễn JSON |
| Lab11/app/services | SQLite, nghiệp vụ và giao dịch cập nhật |
| Lab11/app/auth, hateoas | Phát và kiểm tra JWT cục bộ, sinh liên kết theo trạng thái |
| Lab11/tools | Tạo token, demo tiến trình thật, xuất và kiểm tra hợp đồng |
| Lab11/tests/unit, tests/integration | Kiểm thử thành phần và HTTP thật |
| Lab11/logs, Lab11/screenshots | Nhật ký thực thi và ảnh chụp chạy nền |
| openapi.yaml | Hợp đồng OpenAPI 3.0.3 của toàn bộ tám thao tác |

## Cài đặt và thiết lập PowerShell

Từ thư mục chứa README, chạy các lệnh sau. Cần Python 3.11 trở lên và curl.exe hỗ trợ --json. Phiên bản kiểm thử thực tế là Python 3.14.

~~~powershell
Set-Location .\Lab11
python -m venv .venv
$lab11Py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $lab11Py -m pip install -r requirements.txt
$env:LAB11_JWT_SECRET = (& $lab11Py -c "import secrets; print(secrets.token_hex(32))")
$env:LAB11_DB_PATH = '.lab11/orders.sqlite3'
~~~

Hai biến trên áp dụng cho phiên PowerShell hiện tại và các tiến trình con. Nếu khởi động server từ phiên khác, đặt lại giá trị secret tương ứng trước khi tạo token. Tệp .env.example ghi danh sách biến. Server đọc biến môi trường và tạo bảng khi khởi động. Secret cần ít nhất 32 byte UTF-8. Thư mục dữ liệu cục bộ .lab11 và tệp .env được loại khỏi Git.

## Chạy server và thử API

~~~powershell
$lab11Token = (& $lab11Py -B -m tools.token --subject demo-user --ttl 900)
$lab11Server = Start-Process -FilePath $lab11Py -ArgumentList '-B','-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000' -WindowStyle Hidden -PassThru
$orders = 'http://127.0.0.1:8000/api/v1/orders'
$auth = "Authorization: Bearer $lab11Token"
curl.exe --retry 5 --retry-connrefused -H $auth $orders

$payload = '{"customer":"Minh","items":[{"sku":"BOOK-11","quantity":2,"unit_price_cents":1250}]}'
$created = ($payload | curl.exe --silent --show-error -H $auth --json '@-' $orders) | ConvertFrom-Json
$created
$origin = 'http://127.0.0.1:8000'
curl.exe -i -H $auth "$origin$($created._links.self.href)"
curl.exe -i -X POST -H $auth "$origin$($created._links.pay.href)"
curl.exe -i -X DELETE -H $auth "$origin$($created._links.self.href)"
~~~

Swagger UI tại http://127.0.0.1:8000/docs. Chọn Authorize, nhập giá trị token, rồi thử các thao tác. Tài nguyên Swagger UI được phục vụ từ chính tiến trình Lab. JSON sống tại http://127.0.0.1:8000/openapi.json; YAML tại http://127.0.0.1:8000/openapi.yaml. Trong Postman, chọn Bearer Token ở tab Authorization. Dừng cây tiến trình do phiên này tạo bằng lệnh taskkill.exe /PID $lab11Server.Id /T /F.

## Tài nguyên và giả định nghiệp vụ

| Thao tác | Thành công | Điều kiện |
| --- | --- | --- |
| GET /api/v1/orders | 200 | Danh sách và liên kết collection |
| POST /api/v1/orders | 201 | Tạo đơn PENDING và trả Location |
| GET /api/v1/orders/{order_id} | 200 | Biểu diễn chi tiết của đơn |
| PUT /api/v1/orders/{order_id} | 200 | Thay thế toàn bộ customer và items của đơn PENDING đã có |
| DELETE /api/v1/orders/{order_id} | 200 | Xóa đơn PENDING hoặc CANCELLED |
| POST /api/v1/orders/{order_id}/pay | 200 | PENDING → PAID |
| POST /api/v1/orders/{order_id}/cancel | 200 | PENDING → CANCELLED |
| POST /api/v1/orders/{order_id}/ship | 200 | PAID → SHIPPED |

Slide 39 minh họa DELETE đơn PAID trả 409. Điều kiện PUT, xóa PENDING/CANCELLED và trạng thái cuối CANCELLED/SHIPPED là giả định của Lab. Mọi đơn có liên kết self và collection. PENDING thêm pay/cancel, PAID thêm ship. DELETE trả xác nhận xóa kèm liên kết collection.

API nhận customer và items. Mỗi item có sku, quantity nguyên dương và unit_price_cents nguyên dương. Giá dùng đơn vị cent. Lỗi có dạng {"code":"…","message":"…"}. Mã 400 cho JSON, schema hoặc ID không hợp lệ, 401 kèm WWW-Authenticate cho Bearer không hợp lệ, 404 cho đơn không tồn tại, 409 cho xung đột trạng thái. Chỉ chấp nhận một header Authorization. JWT kiểm tra HS256 cố định, chữ ký, sub, iss, aud, iat và exp. Các thao tác sửa, chuyển trạng thái và xóa đọc rồi ghi trong cùng giao dịch SQLite BEGIN IMMEDIATE, tuần tự hóa các yêu cầu cạnh tranh.

## Kiểm thử, demo và hợp đồng

Từ Lab11, dùng cùng biến $lab11Py đã tạo trong bước cài đặt.

~~~powershell
& $lab11Py -B -m unittest discover -s tests/unit -v
& $lab11Py -B -m unittest discover -s tests/integration -v
& $lab11Py -B -m tools.export_contract --check
& $lab11Py -B -m tools.demo --logs .\logs
~~~

Integration tự mở tiến trình Uvicorn và cổng loopback khả dụng, dùng SQLite tạm và HTTPX. Các ca kiểm tra mã HTTP, body, dữ liệu đọc lại và liên kết chuyển trạng thái. Lệnh kiểm tra hợp đồng dùng OpenAPI validator và so sánh YAML với schema sinh từ API. Dùng & $lab11Py -B -m tools.export_contract để tái xuất sau khi thay đổi API có chủ ý.

Demo tự tạo một database tạm và đơn 102 PENDING, rồi gửi request vào Uvicorn thật. Nhật ký ghi GET 200 cùng _links, POST Pay 200 với PAID và DELETE 409. Demo cũng kiểm tra 401 khi thiếu Bearer và xác nhận đơn vẫn PAID bằng GET. Sau đó POST tạo đơn mới trả 201 với Location của đơn 103. Có thể chọn thư mục log khác bằng --logs để giữ trace đã thu.

Lần chạy bàn giao từ môi trường ảo sạch trên Windows cho kết quả **37 PASS, 0 FAIL, 0 SKIP** gồm [18 Unit](Lab11/logs/unit-tests.log) và [19 Integration](Lab11/logs/integration-tests.log). Xem [trace demo](Lab11/logs/demo.log), [log Uvicorn](Lab11/logs/demo-server.log), [ảnh log](Lab11/screenshots/demo-log.png) và [ảnh Swagger UI](Lab11/screenshots/swagger-ui.png). Ảnh chụp dùng Chrome chạy nền với log và trang /docs thật. Xem thêm [các ảnh phản hồi](Lab11/screenshots/) và [kết quả so khớp OpenAPI](Lab11/logs/openapi.log). Demo ghi lại demo.log và demo-server.log. Hai lệnh unittest in kết quả ra terminal, có thể thêm *> logs/unit-tests.log hoặc *> logs/integration-tests.log vào lệnh tương ứng để lưu lần chạy mới.

## Giới hạn

Lab là mô phỏng đơn tiến trình trên loopback và dùng HTTP cục bộ. SQLite tuần tự hóa ghi; danh sách chưa phân trang. Token HS256 dùng secret cục bộ, thời hạn ngắn và cùng quyền quản lý cho các token hợp lệ. Lab chưa triển khai TLS, cấp lại/thu hồi token, phân quyền theo từng đơn, giao dịch thanh toán hoặc vận chuyển thật.
