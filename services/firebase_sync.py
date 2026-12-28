"""Gửi ảnh chụp mới nhất của ba vị trí tới Firebase Realtime Database."""

import base64
import json
import re
import time
from queue import Empty, Queue
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sources.open_meteo import hour_text

SYNC_PATH = 'hcmute_iot/latest'
FIREBASE_URL = re.compile(
    r'https://[a-z0-9-]+(?:\.firebaseio\.com|\.[a-z0-9-]+\.firebasedatabase\.app)'
)


def load_config(path):
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    url = config['database_url'].strip().rstrip('/')
    if not FIREBASE_URL.fullmatch(url):
        raise ValueError('Nhập URL HTTPS của Realtime Database, không kèm đường dẫn.')
    api_key = config['web_api_key'].strip()
    email = config['email'].strip()
    if not api_key or '@' not in email:
        raise ValueError('Điền Web API Key và email Firebase Authentication.')
    return url, api_key, email


def request_json(url, method, body):
    req = Request(url, data=json.dumps(body, allow_nan=False).encode('utf-8'),
                  method=method, headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=8) as response:
        return json.load(response)


AUTH_ERRORS = {
    'INVALID_LOGIN_CREDENTIALS', 'INVALID_PASSWORD', 'EMAIL_NOT_FOUND',
    'INVALID_EMAIL', 'MISSING_PASSWORD', 'USER_DISABLED', 'OPERATION_NOT_ALLOWED',
    'API_KEY_INVALID', 'PROJECT_NOT_FOUND', 'CONFIGURATION_NOT_FOUND',
    'TOO_MANY_ATTEMPTS_TRY_LATER', 'API_KEY_SERVICE_BLOCKED',
    'API_KEY_HTTP_REFERRER_BLOCKED',
}


def auth_error_code(exc):
    try:
        error = json.loads(exc.read(65536))['error']
        codes = [error.get('message', '').split(' : ', 1)[0]]
        codes.extend(item.get('reason') for item in error.get('details', []))
        return next((code for code in codes if code in AUTH_ERRORS), 'UNKNOWN')
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 'UNKNOWN'


def snapshot(sites):
    values = {}
    for site, rows in enumerate(sites, 1):
        stamp, (temp, humidity, co) = rows[-1]
        values[str(site)] = {
            'sample_unix': stamp, 'time_vn': hour_text(stamp, '%Y-%m-%d %H:%M:%S'),
            'temp_C': temp, 'humidity_pct': humidity, 'CO_ppm': co,
        }
    return values


def show_write_error(url, source, token, uid):
    # Chỉ dùng tên dự án để chẩn đoán. Firebase xác thực token khi ghi.
    try:
        payload = token.split('.')[1]
        project = json.loads(base64.urlsafe_b64decode(payload + '==='))['aud']
    except (IndexError, ValueError, KeyError, TypeError):
        project = 'không xác định'
    print(f'Dự án đăng nhập: {project}', flush=True)
    print(f'UID đăng nhập: {uid}', flush=True)
    print(f'Địa chỉ ghi: {url}/{SYNC_PATH}/{source}', flush=True)


class FirebaseSync:
    def __init__(self, config, password):
        self.url, self.api_key, self.email = config
        self.password = password
        self.token = None
        self.expires = 0
        self.pending = False
        self.results = Queue()
        self.last_sent = {}
        self.retry_after = 0
        self.auth_stopped = False
        self.status = 'Firebase · Chờ dữ liệu'

    def send(self, source, sites):
        try:
            sent_source, data, message, stop = self.results.get_nowait()
        except Empty:
            pass
        else:
            self.pending = False
            self.auth_stopped = stop
            self.status = message
            if data is None:
                self.retry_after = time.monotonic() + 20
            else:
                self.last_sent[sent_source] = data

        if self.auth_stopped or self.pending or not sites or time.monotonic() < self.retry_after:
            return self.status
        data = snapshot(sites)
        if data != self.last_sent.get(source):
            self.pending = True
            self.status = 'Firebase · Đang gửi…'
            Thread(target=self.upload, args=(source, data), daemon=True).start()
        return self.status

    def upload(self, source, data):
        try:
            if self.token is None or time.monotonic() >= self.expires:
                query = urlencode({'key': self.api_key})
                auth = request_json(
                    f'https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?{query}',
                    'POST', {'email': self.email, 'password': self.password,
                             'returnSecureToken': True},
                )
                self.token = auth['idToken']
                self.uid = auth.get('localId', 'không xác định')
                self.expires = time.monotonic() + max(0, int(auth['expiresIn']) - 60)
        except HTTPError as exc:
            code = auth_error_code(exc)
            stop = 400 <= exc.code < 500
            message = f'Firebase · Đăng nhập lỗi ({exc.code}) · {code}'
            if stop:
                message += ' · Đã dừng thử lại'
            self.results.put((source, None, message, stop))
            return
        except (OSError, ValueError, KeyError):
            self.results.put((source, None, 'Firebase · Không kết nối được Authentication', False))
            return

        try:
            query = urlencode({'auth': self.token})
            request_json(f'{self.url}/{SYNC_PATH}/{source}.json?{query}', 'PUT', {
                'sites': data, 'uploaded_at_ms': {'.sv': 'timestamp'},
            })
        except HTTPError as exc:
            stop = exc.code in (401, 403)
            message = f'Firebase · Ghi lỗi ({exc.code})'
            if stop:
                show_write_error(self.url, source, self.token, self.uid)
                message += ' · Đã dừng thử lại. Xem dự án, UID và địa chỉ ghi trong CMD.'
            self.results.put((source, None, message, stop))
        except (OSError, ValueError):
            self.results.put((source, None, 'Firebase · Lỗi kết nối dữ liệu', False))
        else:
            self.results.put((source, data, f'Firebase · Đã gửi {source}', False))
