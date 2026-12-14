import os

from dotenv import load_dotenv

load_dotenv()

# --- DB ---
DB_PATH = os.getenv("DB_PATH", "board.db")

# --- LLM (개발: Ollama / 운영: Gemini) ---
# OpenAI 호환 엔드포인트면 무엇이든 된다.
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:8b")
# qwen3 같은 thinking 모델에서 사고 토큰을 끈다 (Gemini 등에서 거부하면 0)
LLM_NO_THINK = os.getenv("LLM_NO_THINK", "1") == "1"

# --- Embedding ---
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3")

# --- 개발 편의 ---
# 1이면 LLM 호출 없이 고정 응답을 돌려준다 (UI/루프 개발용)
MOCK_LLM = os.getenv("MOCK_LLM", "0") == "1"
# 글 저장 후 AI 태그를 생성할지
AUTO_TAG = os.getenv("AUTO_TAG", "1") == "1"

# --- RAG ---
TOP_K = int(os.getenv("TOP_K", "3"))
MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY", "0.55"))
# 중복 의심 경고 기준 (Dense 코사인)
DUPLICATE_THRESHOLD = float(os.getenv("DUPLICATE_THRESHOLD", "0.80"))
# 유사 글 기준 (duplicate 미만 ~ similar)
SIMILAR_THRESHOLD = float(os.getenv("SIMILAR_THRESHOLD", "0.70"))
# direct/case 분류를 별도 호출로 할지: auto | on | off
RAG_GRADE = os.getenv("RAG_GRADE", "auto")
# 청크 패키징: mmr(기본) | single | adaptive
RAG_PACKAGING = os.getenv("RAG_PACKAGING", "mmr")
# MMR relevance/diversity 균형
RAG_MMR_LAMBDA = float(os.getenv("RAG_MMR_LAMBDA", "0.7"))
# MMR 후보 청크 수
RAG_CANDIDATES = int(os.getenv("RAG_CANDIDATES", "10"))
# MMR에서 선택할 최대 청크 수
RAG_MMR_CHUNKS = int(os.getenv("RAG_MMR_CHUNKS", "3"))
# 1위 글 집중 기준 (top1 - top2)
RAG_MARGIN = float(os.getenv("RAG_MARGIN", "0.05"))
# 프롬프트에 넣을 청크 글자 예산
RAG_BUDGET = int(os.getenv("RAG_BUDGET", "2500"))
# 한 번에 넣을 최대 청크 수
RAG_MAX_CHUNKS = int(os.getenv("RAG_MAX_CHUNKS", "3"))
# 대표 청크 앞뒤 window 반경
RAG_WINDOW = int(os.getenv("RAG_WINDOW", "1"))

# --- 청킹 ---
CHUNK_TARGET = int(os.getenv("CHUNK_TARGET", "500"))
CHUNK_MAX = int(os.getenv("CHUNK_MAX", "700"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "1"))
MIN_COMMENT_CHARS = int(os.getenv("MIN_COMMENT_CHARS", "15"))

# --- Agent ---
MAX_STEPS = int(os.getenv("MAX_STEPS", "8"))
# tool 결과를 LLM messages에 넣기 전 길이 제한
AGENT_TOOL_MAX_CHARS = int(os.getenv("AGENT_TOOL_MAX_CHARS", "8000"))
# 여러 step의 messages 전체 길이 예산 (초과 시 오래된 tool 결과 제거)
AGENT_CONTEXT_MAX_CHARS = int(os.getenv("AGENT_CONTEXT_MAX_CHARS", "24000"))
# 검색 결과가 top1보다 이 값 이상 낮으면 Agent 결과에서 제외
AGENT_SEARCH_MARGIN = float(os.getenv("AGENT_SEARCH_MARGIN", "0.15"))

# --- Agent run 로그 (JSONL, 원문 없이 요약) ---
AGENT_LOG_PATH = os.getenv("AGENT_LOG_PATH", "logs/agent_runs.jsonl")
AGENT_LOG_MAX_BYTES = int(os.getenv("AGENT_LOG_MAX_BYTES", "5242880"))
AGENT_LOG_BACKUP_COUNT = int(os.getenv("AGENT_LOG_BACKUP_COUNT", "3"))

# --- Tool 호출 로그 (JSONL, redaction + rotation) ---
LOG_PATH = os.getenv("LOG_PATH", "logs/tool_calls.jsonl")
LOG_MAX_BYTES = int(os.getenv("LOG_MAX_BYTES", "5242880"))
LOG_BACKUP_COUNT = int(os.getenv("LOG_BACKUP_COUNT", "3"))
# 원문 preview 허용 (로컬 디버깅 전용)
LOG_VERBOSE = os.getenv("LOG_VERBOSE", "0") == "1"
