import json
import math
from typing import Any

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableLambda, RunnableParallel, RunnablePassthrough

from app.db import load_settings
from app.llm import AIError, token_encoding
from app.posts import text_field

TOP_K = 5
# seed 평가: 답변 가능한 질문의 최고점 0.795 이상, 근거 없는 질문은 0.643 이하.
MIN_SCORE = 0.65
CONTEXT_TOKENS = 4000
INSUFFICIENT = '게시판에서 이 질문에 답할 충분한 근거를 찾지 못했습니다. 상황을 더 구체적으로 알려주시거나 새 질문을 남겨 주세요.'


def search_chunks(db, question, ai):
    question = text_field({'question': question}, 'question', 1000)
    name = load_settings().get('VECTOR_INDEX_NAME') or 'post_chunks_vector'
    indexes = list(db.post_chunks.list_search_indexes(name))
    if not indexes or not indexes[0].get('queryable') or indexes[0].get('status') != 'READY':
        raise AIError('게시판 검색 인덱스가 준비되지 않았습니다. 서버에서 재색인 상태를 확인해 주세요.', 503)
    versions = [post['index_version'] for post in db.posts.find(
        {'index_status': 'ready', 'index_version': {'$type': 'string'}}, {'index_version': 1},
    )]
    if not versions:
        return []
    vectors = [ai.embed_query(question)]
    if (not isinstance(vectors, list) or len(vectors) != 1 or not isinstance(vectors[0], list)
            or len(vectors[0]) != ai.dimensions
            or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in vectors[0])):
        raise AIError('질문 embedding 응답이 올바르지 않습니다.')
    # 먼저 활성 버전으로 제한해 비활성 chunk가 검색 후보를 소진하지 않게 한다.
    return list(db.post_chunks.aggregate([
        {'$vectorSearch': {'index': name, 'path': 'embedding', 'queryVector': vectors[0],
                           'numCandidates': 100, 'limit': TOP_K,
                           'filter': {'source_version': {'$in': versions}}}},
        {'$set': {'score': {'$meta': 'vectorSearchScore'}}},
        {'$lookup': {'from': 'posts', 'localField': 'post_id', 'foreignField': '_id', 'as': 'post'}},
        {'$unwind': '$post'},
        {'$match': {'embedding_model': ai.embedding_model, 'post.index_status': 'ready',
                    '$expr': {'$eq': ['$source_version', '$post.index_version']}}},
        {'$sort': {'score': -1, '_id': 1}},
        {'$limit': TOP_K},
        {'$project': {'_id': 0, 'post_id': {'$toString': '$post_id'},
                      'title': '$post.title', 'text': 1, 'score': 1}},
    ], maxTimeMS=10000))


def build_context(chunks, max_tokens=CONTEXT_TOKENS):
    encoding = token_encoding()
    context = []
    seen = set()
    for chunk in chunks[:TOP_K]:
        key = (chunk['post_id'], chunk['text'])
        if key in seen:
            continue
        seen.add(key)
        item = {key: chunk[key] for key in ('post_id', 'title', 'text')}
        def fits(text):
            candidate = context + [dict(item, text=text)]
            return len(encoding.encode(json.dumps(candidate, ensure_ascii=False), disallowed_special=())) <= max_tokens
        if not fits(item['text']):
            low, high = 0, len(item['text'])
            while low < high:
                middle = (low + high + 1) // 2
                if fits(item['text'][:middle]):
                    low = middle
                else:
                    high = middle - 1
            while low and not fits(item['text'][:low]):
                low -= 1
            item['text'] = item['text'][:low]
        if not item['text'] or not fits(item['text']):
            break
        context.append(item)
    return context


def insufficient():
    return {'answer': INSUFFICIENT, 'references': [], 'insufficient_evidence': True}


def answer_question(question, ai, chunks):
    question = text_field({'question': question}, 'question', 1000)
    context = build_context([c for c in chunks if math.isfinite(c['score']) and c['score'] >= MIN_SCORE])
    if not context:
        return insufficient()
    result = ai.answer_with_context(question, context)
    if (not isinstance(result, dict) or type(result.get('insufficient_evidence')) is not bool
            or not isinstance(result.get('answer'), str) or not isinstance(result.get('citations'), list)):
        raise AIError('AI 답변의 형식이 올바르지 않습니다. 다시 시도해 주세요.')
    if result['insufficient_evidence'] or not result['citations']:
        return insufficient()
    if not result['answer'].strip():
        raise AIError('AI 답변이 비어 있습니다. 다시 시도해 주세요.')
    references = {}
    for citation in result['citations']:
        if not isinstance(citation, dict):
            raise AIError('AI 답변의 출처 형식이 올바르지 않습니다.')
        identifier, quote = citation.get('post_id'), citation.get('quote')
        if not isinstance(identifier, str) or not isinstance(quote, str) or len(quote.strip()) < 5:
            raise AIError('AI 답변의 출처를 검증하지 못했습니다. 다시 시도해 주세요.')
        source = next((c for c in context if c['post_id'] == identifier and quote in c['text']), None)
        if source is None:
            raise AIError('AI 답변의 출처를 검증하지 못했습니다. 다시 시도해 주세요.')
        references[identifier] = {'post_id': identifier, 'title': source['title']}
    return {'answer': result['answer'].strip(), 'references': list(references.values()), 'insufficient_evidence': False}


class BoardRetriever(BaseRetriever):
    """활성 버전 규칙을 보존하는 Atlas 검색용 LangChain Retriever."""
    db: Any
    ai: Any

    def _get_relevant_documents(self, query: str) -> list[Document]:
        return [Document(page_content=chunk['text'], metadata={
            key: chunk[key] for key in ('post_id', 'title', 'score')
        }) for chunk in search_chunks(self.db, query, self.ai)]


def build_rag_chain(db, ai):
    def generate(inputs):
        chunks = [dict(document.metadata, text=document.page_content) for document in inputs['documents']]
        return answer_question(inputs['question'], ai, chunks)

    return RunnableParallel(
        question=RunnablePassthrough(), documents=BoardRetriever(db=db, ai=ai),
    ) | RunnableLambda(generate)


def ask(db, question, ai):
    return build_rag_chain(db, ai).invoke(question)
