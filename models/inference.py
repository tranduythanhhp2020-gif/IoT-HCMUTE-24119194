"""Suy luận bằng NumPy với trọng số PyTorch đã học, đầu vào theo giờ Việt Nam."""
from functools import lru_cache

import numpy as np

from config import SAMPLES
from mohinh import HORIZON, WINDOW, TEST_HOURS, MODEL_NAMES


@lru_cache(maxsize=3)
def weights(site):
    with np.load(SAMPLES / f'weights_{site+1}.npz', allow_pickle=False) as saved:
        return dict(saved)


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -60, 60)))


def predict(values, cutoff, params):
    raw = np.array(values, dtype=np.float32)
    hours = (cutoff // 3600 + 7 + np.arange(1-WINDOW, 1)) % 24
    phase = hours * (2*np.pi/24)
    scaled = (raw - params['mean']) / params['std']
    features = np.column_stack((scaled, np.sin(phase), np.cos(phase))).astype('float32')
    hidden = np.zeros(32, dtype=np.float32)
    cell = np.zeros_like(hidden)
    bias = params['lstm.bias_ih_l0'] + params['lstm.bias_hh_l0']
    # Thứ tự cổng của torch.nn.LSTM là input, forget, candidate, output.
    for x in features:
        gates = params['lstm.weight_ih_l0'] @ x + params['lstm.weight_hh_l0'] @ hidden + bias
        i, f, g, o = np.split(gates, 4)
        cell = sigmoid(f)*cell + sigmoid(i)*np.tanh(g)
        hidden = sigmoid(o)*np.tanh(cell)
    output = params['fc.weight'] @ hidden + params['fc.bias']
    ridge = np.append(features.ravel(), 1.) @ params['ridge']
    result = {'Naive': raw[-HORIZON:].tolist()}
    for name, vector in [('LSTM', output), ('Ridge', ridge)]:
        forecast = vector.reshape(HORIZON, 3)*params['std'] + params['mean']
        forecast[:, 1] = forecast[:, 1].clip(0, 100)
        forecast[:, 2] = forecast[:, 2].clip(min=0)
        result[name] = forecast.tolist()
    return result


def current_report(site, rows, trained):
    recent = rows[-(WINDOW+TEST_HOURS):]
    if len(recent) < WINDOW+TEST_HOURS or any(b[0]-a[0]!=3600 for a,b in zip(recent,recent[1:])):
        raise ValueError('Cần 120 giờ liên tục để dự báo và đối chiếu.')
    params = weights(site)
    if 'parameters' in trained and trained['cutoff'] <= recent[-1][0]:
        params = {k:np.asarray(v) for k,v in trained['parameters'].items()}
    values = [v for _,v in recent]
    result = dict(device=site+1, cutoff=recent[-1][0], history=values[-TEST_HOURS:], origin='open-meteo')
    batches = [predict(values[j-WINDOW:j], recent[j-1][0], params)
               for j in range(WINDOW, len(values)+1, HORIZON)]
    for name in MODEL_NAMES:
        result[name] = dict(future=batches[-1][name],
                            test=[v for batch in batches[:-1] for v in batch[name]])
    return result
