from config import DEFAULTS
from config import PREFS
from config import TIME_FMT
from config import VN
from contextlib import contextmanager
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
from sources.open_meteo import hour_text
import csv
import json
import math
import os


def timestamp(t):
    return hour_text(t, TIME_FMT+".%f")[:-3]


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def settings():
    obj = read_json(PREFS, {})
    try:
        opts = {k:obj.get(k, v) for k,v in DEFAULTS.items()}
        if (not isinstance(opts["name"], str) or not isinstance(opts["names"], list)
                or len(opts["names"]) != 3 or not all(isinstance(n, str) for n in opts["names"])
                or len(opts["limits"]) != 3 or not all(map(math.isfinite, opts["limits"]))
                or opts["period"] not in [i/2 for i in range(1,11)]
                or not all(isinstance(opts[k], bool) for k in ("dark","custom_photo","custom_face"))):
            raise ValueError
        return opts
    except (TypeError, ValueError, AttributeError):
        return dict(DEFAULTS)


def write_json(path, data):
    path.parent.mkdir(exist_ok=True)
    raw = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(raw, encoding="utf-8")
    os.replace(tmp, path)


@contextmanager
def csv_stream(path, header):
    """Ghi tiêu đề đúng một lần, kể cả khi chưa ghi được mẫu đầu tiên."""
    path.parent.mkdir(exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as stream:
        if not stream.tell():
            csv.writer(stream).writerow(header)
            stream.flush()
        yield stream


def append_csv(path, header, rows, stream=None):
    # Cảnh báo mở tệp riêng, còn dữ liệu dùng luồng đã mở theo cặp.
    with (csv_stream(path, header) if stream is None else nullcontext(stream)) as out:
        csv.writer(out).writerows(rows)
        out.flush()

def load_table(path):
    # Đọc độc lập, không thay đổi nhật ký hoặc mô hình.
    sites = [[],[],[]]
    if Path(path).stat().st_size > 32*1024**2:
        raise ValueError("Tệp lớn hơn 32 MB. Hãy chọn một khoảng thời gian ngắn hơn.")
    with open(path,encoding="utf-8-sig",newline="") as f:
        reader = csv.reader(f,delimiter=";" if ";" in f.readline() else ",")
        f.seek(0)
        head = [s.strip().lower() for s in next(reader,[])]
        def col(*names):
            for name in names:
                if name in head:
                    return head.index(name)
            raise ValueError("Thiếu cột "+names[0]+". Chọn CSV giám sát hoặc CSV mẫu.")
        keys = [col("time","time_vn"),col("device","site"),col("temp_c"),
                col("humidity_pct"),col("gas_ppm","co_ppm")]
        if "model" in head:
            raise ValueError("CSV dự báo có nhiều mô hình. Hãy dùng mục Đánh giá ML.")
        for num,row in enumerate(reader,2):
            if not row:
                continue
            try:
                raw,dev,*nums = [row[k].strip() for k in keys]
                dt = datetime.fromisoformat(raw.replace("Z","+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=VN)
                v = tuple(float(s.replace(",",".")) for s in nums)
                if dev not in ("1","2","3") or not all(map(math.isfinite,v)) or not 0<=v[1]<=100 or v[2]<0:
                    raise ValueError
                sites[int(dev)-1].append((dt.timestamp(), v))
            except (IndexError,ValueError,OSError,OverflowError):
                raise ValueError(f"Dòng {num} không hợp lệ. Cần giờ ISO, mã 1–3 và ba số đo.") from None
    if not any(sites):
        raise ValueError("CSV trống.")
    for rows in sites:
        rows.sort(key=lambda row:row[0])
    return sites, "co_ppm" in head or Path(path).stem.lower() in ("meteo","du_lieu_meteo")
