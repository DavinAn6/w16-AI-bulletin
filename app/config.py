"""서버와 관리 스크립트에서 공유하는 환경 설정."""
import os
from pathlib import Path

from dotenv import dotenv_values

ENV_FILE = Path(__file__).resolve().parents[1] / '.env'
DEFAULT_DB = 'living_qa'
DEFAULT_MODEL = 'gpt-6-luna'
DEFAULT_EMBEDDING_MODEL = 'text-embedding-3-small'


def load_settings():
    # MongoDB URI의 변수는 db.py에서 URL 인코딩한 뒤 치환한다.
    values = dict(dotenv_values(ENV_FILE, interpolate=False))
    values.update(os.environ)
    return values


def vector_index_name():
    return load_settings().get('VECTOR_INDEX_NAME') or 'post_chunks_vector'
