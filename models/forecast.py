from config import HERE
from config import HISTORY
from config import RESULTS
from config import SAMPLES
from config import TIME_FMT
from mohinh import HORIZON
from mohinh import MODEL_NAMES
from mohinh import TEST_HOURS
from pathlib import Path
from services.storage import read_json
from services.storage import write_json
from sources.open_meteo import MODEL_LOCK
from sources.open_meteo import fetch_hourly
from sources.open_meteo import hour_text
import csv
import json
import numpy as np
import os
import subprocess
import sys
import time


def report_path(i):
    return RESULTS / f"du_bao_{i+1}.json"


def load_report(i):
    for path in [report_path(i), SAMPLES/f"du_bao_{i+1}.json"]:
        obj = read_json(path)
        try:
            if not obj or obj["device"] != i+1 or not isinstance(obj["cutoff"],int):
                continue
            for data,size in [(obj["history"],(72,3))]+[
                    (obj[name][field],shape) for name in MODEL_NAMES for field,shape in
                    (("future",(24,3)),("test",(72,3)),("mae",(3,)),("radius",(3,)))]:
                a = np.asarray(data)
                if a.shape != size or not np.isfinite(a).all():
                    raise ValueError
            return obj
        except (KeyError, TypeError, ValueError):
            continue


def train(device, offline, messages):
    try:
        if offline:
            with np.load(SAMPLES/f"tphcm_{device+1}.npz",allow_pickle=False) as f:
                raw,cutoff = f["raw"],int(f["cutoff"])
        else:
            cutoff = int(time.time()//3600)*3600
            messages.put(("progress",device,"Đang tải dữ liệu 60 ngày…"))
            raw = fetch_hourly(device,cutoff)
        messages.put(("progress",device,"Đang nạp PyTorch…"))
        exe = Path(sys.executable)
        if exe.name.lower()=="pythonw.exe":
            exe=exe.with_name("python.exe")
        with MODEL_LOCK:
            with subprocess.Popen([str(exe),"-I",str(HERE/"hoc.py")], stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                    errors="replace",creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
                proc.stdin.write(json.dumps([raw.tolist(),cutoff])+"\n")
                proc.stdin.close()
                result=None
                log=[]
                for line in proc.stdout:
                    try:
                        kind,value=json.loads(line)
                    except (ValueError,TypeError):
                        log.append(line)
                        continue
                    if kind=="progress":
                        messages.put((kind,device,value))
                    elif kind=="result":
                        result=value
                    else:
                        log.append(str(value))
                if proc.wait() or result is None:
                    raise RuntimeError("".join(log)[-550:] or "Lỗi tiến trình huấn luyện.")
        result.update(device=device+1, origin="sample" if offline else "open-meteo")
        save_predictions(RESULTS / result['origin'], result)
        write_json(report_path(device),result)
        messages.put(("done",device,result))
    except Exception as exc:
        messages.put(("error",device,str(exc)))


def prediction(result, name, check, i):
    """Khoảng dự đoán thực nghiệm, không giả định sai số có phân phối chuẩn."""
    observed = np.asarray(result["history"])[:,i]
    test = np.asarray(result[name]["test"])[:,i]
    radius = result[name]["radius"][i]
    if check:
        ix = np.linspace(0,71,HISTORY).round().astype(int)
        return result["cutoff"]+(ix-71)*3600, observed[ix],test[ix],None
    t = result["cutoff"]+np.arange(-24,25)*3600
    actual = np.r_[observed[-25:], np.full(24,np.nan)]
    future = np.r_[np.full(24,np.nan), observed[-1], np.asarray(result[name]["future"])[:,i]]
    lower, upper = future-radius, future+radius
    lower[24] = upper[24] = observed[-1]
    if i != 0:
        lower = np.maximum(0,lower)
    if i == 1:
        upper = np.minimum(100,upper)
    return t, actual, future, (lower,upper)


def export_forecast(file, result, check=False):
    out = csv.writer(file)
    out.writerow(["time_vn","device","model","temp_C","humidity_pct","CO_ppm"])
    for j in range(TEST_HOURS if check else HORIZON):
        t = hour_text(result["cutoff"]+(j-71 if check else j+1)*3600,TIME_FMT)
        if check:
            out.writerow([t,result["device"],"observed",*result["history"][j]])
        for name in MODEL_NAMES:
            vals = result[name]["test" if check else "future"][j]
            out.writerow([t,result["device"],name,*(round(v,5) for v in vals)])



def save_predictions(directory, result):
    directory.mkdir(exist_ok=True, parents=True)
    for check,stem in [(True,"kiem_tra_72h"), (False,"du_bao_24h")]:
        path=directory/f"{stem}_{result['device']}.csv"
        tmp=path.with_suffix(".tmp")
        with tmp.open("w",encoding="utf-8",newline="") as f:
            export_forecast(f,result,check)
        os.replace(tmp,path)

def scores(y, pred):
    err = pred-y
    denom = np.sum((y-np.mean(y))**2)
    return (np.mean(np.abs(err)), np.sqrt(np.mean(err**2)),
            1-np.sum(err**2)/denom if denom>1e-12 else None)
