"""글 저장 후 AI 태그를 생성해 post_ai_tags에 저장한다."""

import config
import repo
from tools import registry


def generate(post):
    result = registry.run(
        "suggest_tags",
        {"title": post["title"], "body": post["body"], "limit": 5},
    )
    if not result["ok"]:
        return None

    tags = result["result"]["tags"]
    repo.replace_ai_tags(post["id"], tags, config.LLM_MODEL)
    return tags
