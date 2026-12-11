import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import dotenv_values
from pymongo import MongoClient


def load_settings():
    values = dict(dotenv_values(Path(__file__).resolve().parents[1] / '.env', interpolate=False))
    values.update(os.environ)
    return values


def connect_database():
    # URI 내부 자격 증명 치환은 dotenv의 일반 문자열 치환과 달리 URL 인코딩한다.
    values = load_settings()
    uri = values.get('MONGODB_URI')
    if not uri:
        raise RuntimeError('.env에 MONGODB_URI를 설정해 주세요.')
    for name in ('MONGODB_USERNAME', 'MONGODB_PASSWORD'):
        encoded = quote_plus(values.get(name) or '')
        uri = uri.replace('${' + name + '}', encoded).replace('$' + name, encoded)
    if '<db_password>' in uri and values.get('MONGODB_PASSWORD'):
        uri = uri.replace('<db_password>', quote_plus(values['MONGODB_PASSWORD']))
    client = MongoClient(uri, tz_aware=True, serverSelectionTimeoutMS=10000, connectTimeoutMS=10000)
    return client, client[values.get('MONGODB_DB') or 'living_qa']
