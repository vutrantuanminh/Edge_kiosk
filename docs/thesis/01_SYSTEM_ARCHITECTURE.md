# Kiến trúc hệ thống và luồng dữ liệu

**Edge Kiosk · Phase 01 · Cập nhật 29/12/2026**
Branch `refactor/restructure-kiosk` · HEAD `ef2d02221a60b05fcdd3a81dd67b22caac8ae49f`
Đối chiếu mã trong working tree và kết quả kiểm thử ngày 29/12/2026. [Quy ước nguồn và phiên bản](00_PROJECT_OVERVIEW.md)

[00](00_PROJECT_OVERVIEW.md) · **01** · [02](02_TECHNOLOGY_STACK.md) · [03](03_CODEBASE_MAP.md) · [04](04_FUNCTIONAL_INVENTORY.md) · [05](05_KNOWLEDGE_MAP.md) · [06](06_THESIS_READINESS.md) · [07](07_OPEN_QUESTIONS.md)

**S — Mô hình tổng hợp từ mã.** Hai client dùng chung một REST API. Kiosk chạy nhận diện và lưu trạng thái tại biên. NestJS tổ chức nghiệp vụ thành các module trong cùng ứng dụng. Ranh giới dưới đây biểu diễn tiến trình và dữ liệu, không ấn định số máy vật lý.

## 1. Các thành phần và giao tiếp

```mermaid
flowchart LR
  subgraph Edge["Kiosk Python"]
    CAM[CameraThread] -->|vector| AI[FaceEngine]
    AI -->|kết quả| CAM
    CAM -->|Qt signal| UI[KioskUI]
    RFID[RFIDService] -->|RFIDThread và Qt signal| UI
    UI --> DM[KioskDataManager]
    DM <--> SQL[(SQLite)]
    DM --> HTTP[KioskAPIClient]
    AI --> HTTP
    AI <--> NPZ[(NPZ cục bộ)]
  end
  Camera[Camera USB hoặc CSI] --> CAM
  P[PN532] -->|I2C| C[rfid_reader_c]
  C -->|stdout UID| RFID
  P -.->|CircuitPython| RFID
  Static[HTTP tĩnh 8081] -->|HTML CSS JS| Web[Web Admin trong trình duyệt]
  Web -->|fetch API 3002| API
  CLI[CLI quản trị] -->|HTTP| API
  HTTP -->|HTTP JSON và tải file| API
  subgraph Server["Máy chạy backend"]
    API[NestJS controllers] --> SV[Services]
    SV --> ORM[TypeORM]
    SV -->|execFile| PY[Python đăng ký và xóa]
    PY <--> FILE[(NPY JPG NPZ)]
    API -->|photo và face-db| FILE
    SV -.->|scan hardware --once| RC[Đầu đọc C phía backend]
  end
  ORM <--> DB[(PostgreSQL)]
```

**X.** [KioskUI.__init__](../../kiosk/ui/kiosk_app.py) tạo client, store, manager, engine, thread và signal. [RFIDService](../../kiosk/iot/rfid_service.py) quản lý tiến trình C hoặc driver Python. [apiFetch](../../web_admin/index.html) và [KioskAPIClient](../../kiosk/core/api_client.py) gọi API theo URL cấu hình. [bootstrap](../../backend/src/main.ts) đặt prefix `/api`. [AppModule](../../backend/src/app.module.ts) đăng ký controller gốc, bảy module nghiệp vụ và chín entity.

**Vị trí xử lý.** Chức năng quét phần cứng trên web gọi `EquipmentsService.scanRfidHardware`, tìm binary và I2C trên máy **backend**. Backend gọi `rfid_reader_c --once` và chờ tối đa 15 giây. Tiến trình kết thúc sau UID đầu tiên. Kiosk gọi binary không có cờ này để đọc liên tục. Đăng ký qua web chạy Python trên máy chủ, còn nhận diện trực tiếp chạy trong kiosk. Tệp NPZ có thể là hai bản trên hai máy. Xem [backend/src/equipments/equipments.service.ts](../../backend/src/equipments/equipments.service.ts), [backend/src/teachers/teachers.service.ts](../../backend/src/teachers/teachers.service.ts), [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py).

**Khởi động và chọn máy chủ.** [Script Jetson](../../scripts/start_kiosk_jetson.sh) nạp `runtime.env` nếu đọc được, chạy `make` cho RFID, kiểm tra khóa tiến trình và quyền I2C. Khi có `backend/node_modules`, thiếu `KIOSK_BACKEND_URL` và chưa thấy tiến trình `nest start`, script chạy backend dev. [Kiosk](../../kiosk/core/config.py) ưu tiên URL đã đặt, sau đó dùng `DEFAULT_BACKEND_IP` hoặc tự chọn IP với cổng 3002. Chỉ đặt `DEFAULT_BACKEND_IP` vẫn có thể kích hoạt nhánh khởi động backend cục bộ.

**Web Admin.** Sơ đồ dùng cổng mặc định khi chạy [open_admin.sh](../../scripts/open_admin.sh). Trình duyệt tải trang tĩnh rồi gửi yêu cầu trực tiếp đến API. Khi bật `KIOSK_API_KEY`, middleware cho phép `/health` và `OPTIONS` đi qua. Kiosk kiểm tra `/health`. Web Admin kiểm tra `/teachers` để phát hiện lỗi 401. [main.ts](../../backend/src/main.ts), [index.html](../../web_admin/index.html).

## 2. Tầng và quyền quyết định

| Tầng logic (S) | Hiện thực và trách nhiệm (X) |
|---|---|
| Thu nhận | OpenCV lấy frame. `CameraThread.run` phát hiện, trích vector, hỏi `match_face`. `RFIDService.trigger_tag` chuyển UID qua callback, `RFIDThread` phát signal. [kiosk/ui/kiosk_app.py](../../kiosk/ui/kiosk_app.py), [kiosk/iot/rfid_service.py](../../kiosk/iot/rfid_service.py) |
| Tương tác | `KioskUI` giữ phiên, danh sách quét, sự cố, chế độ và xác nhận. Web giữ các mảng cache trong JS, tính quá hạn và KPI ngay trên trình duyệt. [web_admin/index.html](../../web_admin/index.html) |
| Điều phối biên | `should_use_local_store` chọn local khi offline hoặc có lệnh chờ. `run_sync_cycle` thăm dò, gửi lại, cập nhật cache. HTTP là lời gọi đồng bộ trong Python, một số luồng được đẩy sang worker. [kiosk/core/data_manager.py](../../kiosk/core/data_manager.py) |
| Hợp đồng và nghiệp vụ | Controller nhận DTO. `ValidationPipe` biến đổi và từ chối trường ngoài whitelist. Service kiểm tra quy tắc, khóa bản ghi, cập nhật trạng thái. [backend/src/main.ts](../../backend/src/main.ts), [backend/src/transactions/transactions.controller.ts](../../backend/src/transactions/transactions.controller.ts), [backend/src/transactions/transactions.service.ts](../../backend/src/transactions/transactions.service.ts) |
| Lưu trữ | PostgreSQL lưu trạng thái chung đã được service chấp nhận. SQLite giữ bản sao và lệnh chưa xác nhận. Ảnh và vector nằm trên filesystem. Không thấy một transaction chung bao phủ cả ba kho. [backend/src/data-source.ts](../../backend/src/data-source.ts), [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py), [kiosk/ai/enroll_from_image.py](../../kiosk/ai/enroll_from_image.py) |

## 3. Từ một lần quét đến một phiếu

```mermaid
sequenceDiagram
    actor U as Giảng viên
    participant K as KioskUI
    participant D as KioskDataManager
    participant L as SQLite
    participant A as API NestJS
    participant P as PostgreSQL
    U->>K: Quét mặt và thẻ, thứ tự có thể khác nhau
    K->>D: Tra giáo viên và phiếu active
    D-->>K: Kết quả từ API hoặc cache
    K-->>U: Danh sách mượn hoặc trả
    U->>K: Xác nhận
    K->>D: borrow_equipments hoặc return_equipments
    Note over D: Tạo clientTxId và occurredAt
    alt Online và không có pending
        D->>A: POST borrow hoặc return
        A->>P: Kiểm tra, khóa và ghi trong transaction
        P-->>A: Kết quả
        A-->>D: Phiếu hoặc lỗi nghiệp vụ
        opt Thành công
            D->>L: Cập nhật cache
        end
    else Offline, còn pending hoặc mất phản hồi khi gửi
        D->>L: Ghi cache và PENDING cùng transaction local
        D-->>K: Kết quả offline nếu ghi thành công
        Note over D,A: Worker chạy ở chu kỳ sau
        D->>A: replay_request với payload đã lưu
        A->>P: Tìm kết quả cũ hoặc xử lý lệnh
        A-->>D: Phản hồi
        D->>L: SYNCED, giữ PENDING hoặc CONFLICT
    end
```

Sơ đồ rút gọn nhánh lỗi mạng vào nhánh local. Nếu server đã commit rồi mất phản hồi, cùng mã giao dịch được dùng lại. Nếu SQLite thiếu dữ liệu để ghi, lệnh có thể bị từ chối tại kiosk. Xem [borrow_equipments, return_equipments](../../kiosk/core/data_manager.py), [record_offline_borrow, record_offline_return](../../kiosk/core/offline_store.py).

### Điều khiển phiên

- `UNIFIED_READY` nhận thẻ trước hoặc sau mặt. `_lookup_worker` tra tài khoản và phiếu, `_face_lookup_seq` loại kết quả tra cứu thuộc phiên cũ. `_on_teacher_lookup_done` chọn `TRA` khi có phiếu với items, nếu không thì đi theo nhánh mượn khi định danh hợp lệ. Có chuyển tay khi trạng thái offline chưa rõ. `retry_face_only` giữ thiết bị đã quét.
- `submit_transaction` kiểm tra `_tx_in_flight`, chụp dữ liệu phiên cho worker, trả kết quả qua `SyncSignalBridge.tx_finished`. `TRANSACTION_RESULT` hiển thị kết quả rồi reset. Các hằng mặc định là 25 giây cho phiên thường và 5 giây cho màn kết quả. Menu quản lý đặt 60 giây. Trang thêm, sửa và các bảng khi hiển thị dữ liệu đặt 90 giây.
- `initUI` đặt camera bên trái và các trang nghiệp vụ trong `right_stack` bên phải. Khi vào quản lý, kiosk tạm dừng thu hình, ẩn khung camera và xóa bộ lọc cũ. `reset_to_ready` khôi phục màn hình nhận diện.
- Thẻ quản lý dẫn tới `MANAGER_MODE`, danh sách, thêm, sửa, lịch sử hoặc sự cố. `_enter_manager_mode` kiểm tra trạng thái và mã tòa. Đây là kiểm tra tại client. Chưa xác minh quyền theo người dùng ở từng API.

Căn cứ tại [KioskState, on_rfid_scanned, submit_transaction, reset_to_ready](../../kiosk/ui/kiosk_app.py).

### Vòng đời và quy tắc đối soát

| Sự kiện | Phiếu và dòng thiết bị | Tác động lên thiết bị, sự cố |
|---|---|---|
| Mượn | `createBorrow` khóa giáo viên active, kiểm tra phiếu mở, khóa thiết bị theo ID đã sắp xếp, kiểm tra cùng tòa, tạo `active` với item `borrowed` | `available → borrowed`. Lỗi bên trong transaction làm hủy các ghi cùng giao dịch. |
| Trả đúng | Item `returned` | `available`, xóa thông tin báo sự cố hiện thời. |
| Báo hỏng/mất | Item `damaged` hoặc `lost` | Cùng trạng thái trên thiết bị, thêm incident `open` tương ứng. |
| Bỏ sót | Item `missing` | Thiết bị `lost`, incident loại `missing`. |
| Quét ngoài phiếu | Thêm item `wrong` nếu EPC tra ra thiết bị và yêu cầu trả đã qua kiểm tra | Không chuyển trạng thái của thiết bị ngoài phiếu trong nhánh này. |
| Kết thúc trả | Cập nhật phiếu cũ thành `completed`, ghi `completedAt` và `returnClientTxId` | Không tạo phiếu loại return riêng. |
| Hủy | `cancel` chỉ chấp nhận `active` và đổi thành `cancelled` | Hoàn thiết bị có item `borrowed` về `available`. Mã hủy giữ nguyên itemStatus. |
| Khắc phục | `EquipmentsService.update` chuyển từ trạng thái khác sang `available` | Đóng các incident đang mở của **thiết bị**. |

Kiosk yêu cầu xác định được ID giảng đường trước khi gửi lệnh mượn. Với client khác, `createBorrow` dùng tòa của thiết bị đầu tiên nếu thiếu `lectureHallId`, rồi kiểm tra mọi thiết bị thuộc cùng tòa. [KioskUI](../../kiosk/ui/kiosk_app.py), [TransactionsService](../../backend/src/transactions/transactions.service.ts).

`processReturn` từ chối sự cố ngoài phiếu, trùng EPC giữa danh sách trả và sự cố, hoặc chỉ quét nhầm mà không xử lý món nào thuộc phiếu. `lectureHallId` và `borrowRef` được kiểm tra khi có giá trị. `borrowRef` có thể khớp ID phiếu hoặc `clientTxId` lúc mượn. Khi trả online, kiosk lấy tham chiếu từ phiếu trong cache, ưu tiên `clientTxId` rồi đến ID phiếu. [KioskDataManager](../../kiosk/core/data_manager.py). Xem [backend/src/transactions/dto/return.dto.ts](../../backend/src/transactions/dto/return.dto.ts), [backend/src/transactions/transactions.service.ts](../../backend/src/transactions/transactions.service.ts), [backend/src/equipments/equipments.service.ts](../../backend/src/equipments/equipments.service.ts).

## 4. Dữ liệu và phạm vi nhất quán

```mermaid
erDiagram
    LECTURE_HALLS ||--o{ MANAGERS : quan_ly
    LECTURE_HALLS ||--o{ EQUIPMENTS : luu_tru
    LECTURE_HALLS ||--o{ TRANSACTIONS : phat_sinh
    MANAGERS o|--o{ TEACHERS : tao
    MANAGERS o|--o{ EQUIPMENTS : tao
    TEACHERS ||--o{ TRANSACTIONS : muon
    TRANSACTIONS ||--o{ TRANSACTION_ITEMS : gom
    EQUIPMENTS ||--o{ TRANSACTION_ITEMS : tham_chieu
    EQUIPMENTS ||--o{ EQUIPMENT_INCIDENTS : gap
    TRANSACTIONS o|--o{ EQUIPMENT_INCIDENTS : lien_quan
```

Sơ đồ biểu diễn khóa ngoại của bảy bảng liên kết. `admins` và `super_managers` là hai entity độc lập trong schema này. Mỗi item tham chiếu một phiếu và một thiết bị. Một incident có thể do quản lý ghi riêng, nên `transactionId` nullable. Tên và dữ liệu hiển thị qua quan hệ có thể phản ánh danh mục sau chỉnh sửa. Căn cứ tại [backend/src/database/migrations/1798416000000-InitialSchema.ts](../../backend/src/database/migrations/1798416000000-InitialSchema.ts), [backend/src/transactions/transaction-item.entity.ts](../../backend/src/transactions/transaction-item.entity.ts), [backend/src/equipments/equipment-incident.entity.ts](../../backend/src/equipments/equipment-incident.entity.ts).

**SQLite.** `OfflineStore._init_db` tạo `lecture_halls_cache`, `managers_cache`, `teachers_cache`, `equipments_cache`, `active_borrows_cache`, `transactions_history_cache` và `sync_queue`. Kết nối bật WAL, `synchronous=NORMAL` và `busy_timeout=10000`. Các thao tác ghi offline dùng `BEGIN IMMEDIATE`, commit hoặc rollback. Có khóa trong tiến trình. Chính sách này không điều phối ghi giữa nhiều kiosk. Xem [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py).

## 5. Đồng bộ và xử lý lỗi

```mermaid
stateDiagram-v2
    [*] --> PENDING: Ghi lệnh local
    PENDING --> SYNCED: Server xác nhận hoặc xóa gặp 404
    PENDING --> PENDING: Lỗi mạng hoặc 401/403, dừng đợt
    PENDING --> CONFLICT: Lỗi nghiệp vụ hoặc JSON lỗi
    SYNCED --> [*]: Dọn sau thời gian lưu
```

- `KioskDataManager` kiểm tra `GET /api/health` khi khởi tạo và trong `run_sync_cycle`. Handler trả trạng thái và thời gian, không truy vấn DB. Sau lần thất bại liên tiếp thứ 2 và các lần chia hết cho 3, worker thử `try_rediscover_backend`. Nếu không cố định URL hoặc IP, client kiểm tra `/equipments` trên địa chỉ ứng viên bằng session hiện tại. [AppController](../../backend/src/app.controller.ts), [KioskAPIClient](../../kiosk/core/api_client.py).
- Worker dùng `_sync_lock` tránh hai chu kỳ chồng nhau. Mặc định đợi 4 giây giữa các chu kỳ, kiểm tra hạn làm mới 20 giây. Lấy tối đa 50 lệnh `PENDING` mỗi lượt theo `id ASC`, tiếp tục đọc theo lô. Lệnh conflict được tách khỏi tập chờ nên các lệnh sau vẫn có thể đi tiếp.
- `_handle_response` xếp 408, 429 và 5xx vào `NetworkConnectionError`. Khi replay, lỗi này và 401/403 giữ lệnh để thử lại. Lỗi nghiệp vụ khác thành conflict, ngoại lệ riêng là xóa thiết bị gặp 404. Phân biệt với gọi trực tiếp, nơi 401/403 đi theo `BackendAPIError`.
- Khi xả xong, manager tải lại giảng đường, cán bộ, giáo viên active, thiết bị, phiếu active và tối đa 100 giao dịch gần nhất. Có kiểm tra pending xen kẽ và dọn `SYNCED` cũ hơn 7 ngày. Các lần tải diễn ra riêng. **S** — Một lỗi giữa chừng có thể để lại cache từ nhiều thời điểm.
- `clientTxId` và `returnClientTxId` có unique index riêng. Service tìm kết quả cũ, có kiểm tra giáo viên. Thêm thiết bị dùng UUID phía client. Chưa có căn cứ cho cam kết xử lý đúng một lần với mọi lệnh. `CONFLICT` cần đối soát riêng.
- Đồng bộ AI dùng `get_face_db_info`, mtime và kích thước, tải tệp tạm rồi thay thế. Khi đăng ký, script Python ghi file trước khi service lưu hồ sơ. **S** — DB thất bại sau khi ghi file có thể để lại vector mồ côi.

Nguồn đối chiếu tại [kiosk/core/data_manager.py](../../kiosk/core/data_manager.py), [kiosk/core/api_client.py](../../kiosk/core/api_client.py), [kiosk/core/offline_store.py](../../kiosk/core/offline_store.py), [backend/src/transactions/transaction.entity.ts](../../backend/src/transactions/transaction.entity.ts), [kiosk/ai/face_engine.py](../../kiosk/ai/face_engine.py) và [backend/src/teachers/teachers.service.ts](../../backend/src/teachers/teachers.service.ts).
