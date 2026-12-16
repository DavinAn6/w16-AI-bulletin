"""RAG·Agent·태그 추천이 공유하는 Atlas 검색과 LangChain 검색기."""
import math
from typing import Any

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from app.config import vector_index_name
from app.llm import AIError
from app.posts import text_field

TOP_K = 5
# seed 평가: 답변 가능한 질문의 최고점 0.795 이상, 근거 없는 질문은 0.643 이하.
MIN_SCORE = 0.65


def search_chunks(db, question, ai):
    question = text_field({'question': question}, 'question', 1000)
    name = vector_index_name()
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


class BoardRetriever(BaseRetriever):
    """활성 버전 규칙을 보존하는 Atlas 검색용 LangChain Retriever."""
    db: Any
    ai: Any

    def _get_relevant_documents(self, query: str) -> list[Document]:
        return [Document(page_content=chunk['text'], metadata={
            key: chunk[key] for key in ('post_id', 'title', 'score')
        }) for chunk in search_chunks(self.db, query, self.ai)]
