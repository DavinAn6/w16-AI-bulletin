"""태그 표기 통일. DB·시드·스크립트가 같은 규칙을 쓴다."""

import re

MAX_TAGS = 5

# 사람이 관리하는 기본 alias 사전. 새 후보는 docs/tag-alias-candidates.md에 먼저 기록한다.
# 한 단계 매핑만 허용한다: alias -> canonical (canonical은 다시 alias가 아니다).
TAG_ALIASES = {
    # English spelling/separator variants
    "embeddings": "embedding",
    "db": "database",
    "context switching": "context-switching",
    "context_switching": "context-switching",
    "chunk size": "chunk-size",
    "ci/cd": "ci_cd",
    "code review": "code_review",
    "code-review": "code_review",
    "project management": "project_management",
    "project-management": "project_management",
    "quality assurance": "quality_assurance",
    "study session": "study-session",
    "stack overflow": "stack-overflow",
    "status code": "status_code",
    "thread safety": "thread-safety",
    "time complexity": "time-complexity",
    # Korean -> existing canonical tags
    "운영체제": "os",
    "알고리즘": "algorithm",
    "동적 계획법": "dp",
    "동적계획법": "dp",
    "다이나믹 프로그래밍": "dp",
    "성능": "performance",
    "문맥 교환": "context-switching",
    "문맥교환": "context-switching",
    "컨텍스트 스위칭": "context-switching",
    "컨텍스트스위칭": "context-switching",
    "임베딩": "embedding",
    "팀워크": "teamwork",
    "스레드": "thread",
    "튜토리얼": "tutorial",
    "코드 리뷰": "code_review",
    "코드리뷰": "code_review",
    "평가": "evaluation",
    "그래프": "graph",
    "프로세스": "process",
    "검색": "retrieval",
    "시간 복잡도": "time-complexity",
    "시간복잡도": "time-complexity",
    "문제 해결": "troubleshooting",
    "트러블슈팅": "troubleshooting",
    "청킹": "chunking",
    "디버깅": "debugging",
    "메모리": "memory",
    "네트워크": "network",
    "오버랩": "overlap",
    "겹침": "overlap",
    "스케줄러": "scheduler",
    "스케줄링": "scheduling",
    "테스트": "testing",
    "캐시": "cache",
    "청크 크기": "chunk-size",
    "청크크기": "chunk-size",
    "배포": "deployment",
    "뮤텍스": "mutex",
    "프로젝트 관리": "project_management",
    "프로젝트관리": "project_management",
    "프록시": "proxy",
    "유사도": "similarity",
    "스터디 세션": "study-session",
    "분석": "analysis",
    "인증": "authentication",
    "자동화": "automation",
    "동시성": "concurrency",
    "컨테이너": "container",
    "데이터베이스": "database",
    "에러": "error",
    "인덱스": "index",
    "격리": "isolation",
    "격리 수준": "isolation",
    "쿠버네티스": "kubernetes",
    "프로브": "probe",
    "파이썬": "python",
    "레디스": "redis",
    "스케일링": "scaling",
    "서버": "server",
    "스택 오버플로우": "stack-overflow",
    "상태 코드": "status_code",
    "스레드 안전성": "thread-safety",
    "임계값": "threshold",
    "타임아웃": "timeout",
    "트랜잭션": "transaction",
    "파라미터": "parameters",
    "매개변수": "parameters",
    "품질 보증": "quality_assurance",
}


def normalize_tags(tags):
    """trim → '#' 제거 → 소문자 → 중복 제거 → 최대 5개."""
    if not tags:
        return []

    out, seen = [], set()
    for raw in tags:
        if not isinstance(raw, str):
            continue
        tag = raw.strip()
        if tag.startswith("#"):
            tag = tag[1:].strip()
        tag = re.sub(r"\s+", " ", tag).lower()
        tag = TAG_ALIASES.get(tag, tag)
        if not tag or tag in seen:
            continue
        seen.add(tag)
        out.append(tag)
        if len(out) >= MAX_TAGS:
            break
    return out


def tag_variants(tag):
    """정규화된 canonical과 같은 그룹의 alias 목록. 빈 입력이면 []."""
    normalized = normalize_tags([tag])
    if not normalized:
        return []
    canonical = normalized[0]
    variants = [canonical]
    for alias, target in TAG_ALIASES.items():
        if target == canonical and alias not in variants:
            variants.append(alias)
    return variants
