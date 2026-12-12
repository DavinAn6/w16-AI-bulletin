from app.summary import summarize_document
from app.llm import token_encoding


def test_summary_policy_owns_prompt_and_limits():
    seen = {}
    class Model:
        def generate_text(self, instructions, text, *, max_output_tokens):
            seen.update(instructions=instructions, text=text, limit=max_output_tokens)
            return '핵심 요약'
    result = summarize_document(Model(), '긴 댓글 🏠 ' * 5000)
    assert result == {'summary': '핵심 요약', 'truncated': True}
    assert len(token_encoding().encode(seen['text'])) <= 6000
    assert seen['limit'] == 600
    assert '댓글의 주장을 검증된 사실처럼 단정' in seen['instructions']
    assert summarize_document(Model(), '짧은 글')['truncated'] is False
