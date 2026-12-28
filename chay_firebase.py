"""Khởi chạy với Firebase. Mật khẩu chỉ tồn tại trong bộ nhớ."""
from getpass import getpass
import sys

from config import HERE
from main import main
from services.firebase_sync import FirebaseSync, load_config


def run():
    try:
        config = load_config(HERE / 'firebase.local.json')
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        print('Kiểm tra firebase.local.json theo HUONG_DAN_FIREBASE.txt.')
        return 1
    print(f'Tài khoản Firebase: {config[2]}')
    password = getpass('Mật khẩu Firebase (nhập ẩn): ')
    if not password:
        return 1
    return main(FirebaseSync(config, password))


if __name__ == '__main__':
    sys.exit(run())
