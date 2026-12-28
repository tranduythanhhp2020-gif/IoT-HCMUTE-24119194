"""Tiến trình học tách biệt, được main.py gọi khi bấm huấn luyện."""
import json
import sys


def send(kind, value):
    print(json.dumps([kind, value], ensure_ascii=True, allow_nan=False), flush=True)


if __name__ == '__main__':
    try:
        data, cutoff = json.loads(sys.stdin.readline())
        from pathlib import Path
        import importlib.util
        import numpy as np

        # Dùng đúng tệp kế bên hoc.py khi chạy với -I. Không khởi động GUI.
        path = Path(__file__).resolve().with_name("mohinh.py")
        spec = importlib.util.spec_from_file_location("mohinh", path)
        model = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(model)
        result = model.fit_models(np.asarray(data, dtype=np.float32), cutoff,
                                  lambda msg: send("progress", msg))
        send("result",result)
    except Exception as exc:
        send("error", str(exc))
        sys.exit(1)
