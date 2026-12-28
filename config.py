from datetime import timedelta
from datetime import timezone
from pathlib import Path
import os


HERE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "HCMUTE-IoT"
FOLDER = HERE / "data"
SAMPLES = FOLDER / "snapshot"
STORE = FOLDER / "logs"
RESULTS = FOLDER / "results"

NAME = "Trần Duy Thanh"  # Điền tên của bạn tại đây
CSV_FILE = FOLDER / "data_log.csv"
N_DEVICES, HISTORY, GAS_ALARM = 3, 60, 300
COLUMNS = ["time", "device", "temp_C", "humidity_pct", "gas_ppm"]

VN = timezone(timedelta(hours=7))
TARGETS = ("Nhiệt độ", "Độ ẩm", "CO")
UNITS = ("°C", "%", "ppm")

# ---- LƯU TRỮ VÀ NGUỒN DỮ LIỆU ----
DEFAULTS = {"name": NAME, "names": [f"Thiết bị {i}" for i in range(1,4)],
            "limits": [35, 80, GAS_ALARM], "period": 1., "dark": False,
            "custom_photo": False, "custom_face": False}
SOURCE_NAMES = {"sim": "Giả lập", "meteo": "Open-Meteo", "http": "API JSON", "ws": "WebSocket"}
PREFS = STORE / "cai_dat.json"
ALERTS = STORE / "canh_bao.csv"
ALERT_HEADER = ["time","source","device","metric","value","threshold","unit"]
TIME_FMT = "%Y-%m-%d %H:%M:%S"

RANGES = {"1 giờ": 1, "6 giờ": 6, "12 giờ": 12, "24 giờ": 24, "7 ngày": 168}
LIVE = "Trực tiếp"
