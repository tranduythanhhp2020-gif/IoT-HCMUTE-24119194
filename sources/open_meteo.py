from config import N_DEVICES
from config import VN
from datetime import datetime
from mohinh import PAST_DAYS
from threading import Lock
from urllib.request import urlopen
import json
import math
import numpy as np


CO_TO_PPM = 24.45 / (1000 * 28.01)
MODEL_LOCK = Lock()


class ApiSource:
    key = "meteo"
    interval_ms = 30000
    SITES = [(10.7769, 106.7009), (10.8494, 106.7537), (10.6874, 106.5936)]

    def __init__(self):
        self.source_times = [None]*3
        self.api_times = [("—","—")]*3

    def _get(self, endpoint, fields):
        # Gộp 3 vị trí tại TP.HCM trong một truy vấn.
        lat, lon = zip(*self.SITES)
        query = f"latitude={','.join(map(str, lat))}&longitude={','.join(map(str, lon))}"
        with urlopen(f"https://{endpoint}?{query}&current={fields}&timeformat=unixtime", timeout=10) as r:
            return json.load(r)

    def read_all(self):
        weather = self._get("api.open-meteo.com/v1/forecast",
                            "temperature_2m,relative_humidity_2m")
        air = self._get("air-quality-api.open-meteo.com/v1/air-quality", "carbon_monoxide")
        data = []
        for i in range(N_DEVICES):
            try:
                w = weather[i]["current"]
                co = air[i]["current"]["carbon_monoxide"]
                self.source_times[i] = (int(w["time"]),int(air[i]["current"]["time"]))
                self.api_times[i] = tuple(hour_text(src[i]["current"]["time"],"%H:%M")
                                          for src in (weather,air))
                # CO từ µg/m³ sang ppm ở 25 °C, 1 atm (khối lượng mol 28,01 g/mol).
                values = (w["temperature_2m"], w["relative_humidity_2m"],
                          co * CO_TO_PPM)
                data.append(values if all(map(math.isfinite, values)) else None)
            except (IndexError, KeyError, TypeError):
                data.append(None)
        return data

def hour_text(stamp, fmt="%d/%m %H:%M"):
    return datetime.fromtimestamp(stamp, VN).strftime(fmt)


def fetch_hourly(device, cutoff):
    # Chỉ lấy các mốc đã qua, loại phần dự báo có sẵn của Open-Meteo.
    lat, lon = ApiSource.SITES[device]
    query = (f"latitude={lat}&longitude={lon}&past_days={PAST_DAYS}"
             "&forecast_days=1&timezone=Asia%2FHo_Chi_Minh&timeformat=unixtime")

    def fetch(endpoint, fields):
        with urlopen(f"https://{endpoint}?{query}&hourly={fields}", timeout=20) as r:
            h = json.load(r)["hourly"]
        return {int(t): values for t, *values in zip(h["time"], *(h[k] for k in fields.split(",")))
                if t <= cutoff and None not in values}

    weather = fetch("api.open-meteo.com/v1/forecast", "temperature_2m,relative_humidity_2m")
    air = fetch("air-quality-api.open-meteo.com/v1/air-quality", "carbon_monoxide")
    # Căn theo thời gian, không ghép hai giờ cách xa nhau khi API thiếu dữ liệu.
    stamps = range(cutoff - (24 * PAST_DAYS - 1) * 3600, cutoff + 1, 3600)
    rows = []
    for t in stamps:
        if t in weather and t in air:
            rows.append([*weather[t], air[t][0] * CO_TO_PPM])
        else:
            rows.append([np.nan] * 3)
    return np.asarray(rows, dtype=np.float32)

def hourly_sites(cutoff):
    # Ghép khí tượng và CO đúng giờ UTC, chỉ nhận các mốc đã qua.
    lat, lon = zip(*ApiSource.SITES)
    params = (f"latitude={','.join(map(str,lat))}&longitude={','.join(map(str,lon))}"
              "&past_days=7&forecast_days=1&timeformat=unixtime&timezone=Asia%2FHo_Chi_Minh")

    def query(host, fields):
        with urlopen(f"https://{host}?{params}&hourly={fields}", timeout=20) as r:
            sites = json.load(r)
        if not isinstance(sites, list) or len(sites)!=3:
            raise ValueError("Thiếu vị trí")
        rows = []
        for site in sites:
            h = site["hourly"]
            rows.append({int(t): v for t,*v in zip(h["time"],*(h[f] for f in fields.split(",")))
                         if cutoff-168*3600 <= t <= cutoff and None not in v and all(map(math.isfinite,v))})
        return rows

    weather = query("api.open-meteo.com/v1/forecast", "temperature_2m,relative_humidity_2m")
    air = query("air-quality-api.open-meteo.com/v1/air-quality", "carbon_monoxide")
    return [[(t, (*w[t], a[t][0]*CO_TO_PPM)) for t in sorted(w.keys() & a.keys())]
            for w,a in zip(weather,air)]
