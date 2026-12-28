import time
from config import STORE, TIME_FMT
from services.storage import append_csv
from sources.open_meteo import hourly_sites, hour_text

HEADER = ['time','device','temp_C','humidity_pct','CO_ppm','weather_vn','co_vn']


def fetch(queue):
    try:
        cutoff = int(time.time()//3600)*3600
        sites = hourly_sites(cutoff)
        if any(not rows or rows[-1][0] < cutoff-3600 for rows in sites):
            raise ValueError('Dữ liệu chưa cập nhật')
        queue.put(('sites', sites))
    except Exception as exc:
        queue.put(('network', str(exc)))


def row(t, site, values):
    stamp = hour_text(t, TIME_FMT)
    return [stamp, site+1, *values, stamp, stamp]


def log_sites(sites):
    path = STORE/'meteo.csv'
    records = sorted((row(t,i,v) for i,data in enumerate(sites) for t,v in data[-7:]),
                     key=lambda sample: sample[:2])
    if path.exists():
        with path.open('rb') as f:
            f.seek(max(0, path.stat().st_size-4096))
            recent = f.read().decode('utf8', errors='ignore').splitlines()
        records = [r for r in records if not any(line.startswith(f'{r[0]},{r[1]},') for line in recent)]
    if records:
        append_csv(path, HEADER, records)

