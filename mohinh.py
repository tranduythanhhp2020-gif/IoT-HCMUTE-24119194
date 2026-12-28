"""Mô hình dự báo theo giờ. Chỉ cần PyTorch khi gọi fit_models."""
import numpy as np

PAST_DAYS, WINDOW, HORIZON, TEST_HOURS = 60, 48, 24, 72
EPOCHS = 30
MODEL_NAMES = ("Ridge", "LSTM", "Naive")
CAL_HOURS = 7 * 24


def fit_models(raw, cutoff, progress, *, seed=24119194, future_only=False):
    # Dùng chung đầu vào, thời điểm bắt đầu và tập kiểm tra cho hai mô hình.
    import math
    from datetime import datetime, timedelta, timezone
    import torch
    from torch import nn

    vn = timezone(timedelta(hours=7))
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    n = len(raw)
    # Chế độ thử riêng chỉ tạo dự báo sau chuỗi đầu vào, không tạo điểm kiểm tra.
    split = n if future_only else n - TEST_HOURS - CAL_HOURS
    if split < WINDOW + HORIZON or not np.isfinite(raw[split-WINDOW:]).all():
        raise ValueError("Thiếu dữ liệu theo giờ gần nhất. Hãy thử lại sau.")
    # Chỉ phần học quyết định trung bình và độ lệch chuẩn.
    train = raw[:split]
    mean, std = np.nanmean(train, axis=0), np.nanstd(train, axis=0).clip(min=1e-5)
    normalized = (raw - mean) / std
    # Mã hóa giờ trong ngày theo chu kỳ 24 giờ.
    hours = (np.arange(n) - n + 1 + datetime.fromtimestamp(cutoff, vn).hour) % 24
    phase = hours * (2 * np.pi / 24)
    features = np.column_stack((normalized, np.sin(phase), np.cos(phase))).astype("float32")

    def inputs(origins):
        return np.stack([features[t-WINDOW:t] for t in origins])

    origins = [t for t in range(WINDOW, split-HORIZON+1)
               if np.isfinite(normalized[t-WINDOW:t+HORIZON]).all()]
    if len(origins) < 7 * 24:
        raise ValueError("Không đủ chuỗi 48 giờ liên tục để huấn luyện.")
    X = inputs(origins)
    Y = np.stack([normalized[t:t+HORIZON] for t in origins]).reshape(len(X), -1)
    # 7 ngày hiệu chỉnh, 3 ngày kiểm tra và 1 ngày tương lai, mỗi đợt dùng 48 giờ trước.
    check = inputs([*range(split, n, HORIZON), n])
    progress("Đang huấn luyện hồi quy Ridge…")

    def flatten(x):
        return np.column_stack((x.reshape(len(x), -1), np.ones(len(x))))

    A = flatten(X)
    penalty = np.eye(A.shape[1]) * (0.08 * len(X))
    penalty[-1, -1] = 0  # Không phạt hệ số tự do.
    weights = np.linalg.solve(A.T @ A + penalty, A.T @ Y)
    ridge = flatten(check) @ weights

    class LSTMNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(5, 32, batch_first=True)
            self.fc = nn.Linear(32, HORIZON * 3)

        def forward(self, x):
            out, _ = self.lstm(x)
            return self.fc(out[:, -1])  # Dự báo trực tiếp 24 giờ × 3 chỉ số.

    model = LSTMNet()
    opt = torch.optim.Adam(model.parameters(), lr=0.003)
    loss_fn = nn.MSELoss()
    x, y = torch.from_numpy(X), torch.from_numpy(Y)
    model.train()
    for epoch in range(EPOCHS):
        progress(f"Đang huấn luyện LSTM · {epoch+1}/{EPOCHS}")
        for batch in torch.randperm(len(x)).split(64):
            opt.zero_grad()
            loss = loss_fn(model(x[batch]), y[batch])
            loss.backward()
            opt.step()
    model.eval()
    with torch.no_grad():
        lstm = model(torch.from_numpy(check)).numpy()

    naive = np.vstack([raw[t-HORIZON:t] for t in range(split,n+1,HORIZON)])
    if future_only:
        result = {}
    else:
        result = {"cutoff": cutoff, "history": raw[-TEST_HOURS:].tolist(), "windows":len(X),
              "calibration":raw[split:split+CAL_HOURS].tolist(),"torch":str(torch.__version__)}
        result["parameters"] = {name: tensor.tolist() for name, tensor in model.state_dict().items()}
        result["parameters"].update(mean=mean.tolist(), std=std.tolist(), ridge=weights.tolist())
    for name, pred in zip(MODEL_NAMES, [ridge, lstm, naive]):
        values = pred.copy() if name=="Naive" else pred.reshape(-1,3)*std+mean
        if not np.isfinite(values).all():
            raise ValueError("Mô hình không hội tụ. Hãy thử lại.")
        values[:,1] = values[:,1].clip(0,100)
        values[:,2] = values[:,2].clip(min=0)
        if future_only:
            result[name] = values[-HORIZON:].tolist()
            continue
        cal = values[:CAL_HOURS]
        test = values[CAL_HOURS:-HORIZON]
        # Tính sai số bằng chính độ chính xác của số liệu sẽ lưu trong JSON.
        errors = np.abs(test.astype(float) - raw[-TEST_HOURS:])
        radius = np.sort(np.abs(cal.astype(float)-raw[split:split+CAL_HOURS]),axis=0)[math.ceil(.90*CAL_HOURS)-1]
        result[name] = {"test":test.tolist(),"future":values[-HORIZON:].tolist(),
                        "mae":errors.mean(axis=0).tolist(),"cal":cal.tolist(),
                        "radius":radius.tolist(),"coverage":(errors<=radius).mean(axis=0).tolist()}
    return result
