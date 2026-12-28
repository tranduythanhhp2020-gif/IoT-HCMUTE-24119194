# Giám sát và cảnh báo môi trường IoT

Trần Duy Thanh · MSSV 24119194 · HCM-UTE

Trên Windows có Python 3.12, chạy **CHAY.cmd**. Lần đầu cần mạng để cài các thư viện. Để chạy trong VS Code, chọn môi trường .venv rồi chạy main.py.

Mở HCMUTE.ui bằng Qt Designer. Sau khi sửa thiết kế, chạy XUAT_UI.cmd để tạo lại ui_hcmute.py.

Chọn **Giả lập 1 giây** để thử AUTO/MANUAL và ba thanh điều khiển. Chọn **Open-Meteo** để lấy nhiệt độ, độ ẩm và CO mô hình ngoài trời tại ba vị trí TP.HCM. Mẫu ngoại tuyến và trọng số đi kèm trong data/snapshot.

Tab **Dự báo 24h** dùng LSTM. Tab **Phân tích** xem sai số theo giờ. Chỉ cần CAI_ML.cmd khi muốn học lại. Nút **Mở dữ liệu** mở thư mục data. Nhật ký nằm trong logs, kết quả dự báo trong results.

## Firebase Realtime Database

Dùng CHAY_FIREBASE.cmd để gửi số đo mới nhất của cả ba vị trí lên Firebase. Xem HUONG_DAN_FIREBASE.txt để cấu hình. Dùng CHAY.cmd cho chế độ cục bộ.
