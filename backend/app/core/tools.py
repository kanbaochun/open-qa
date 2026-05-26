"""Tool functions for the DeepAgent — synchronous functions for LangChain compatibility."""

from app.config import settings
from app.core.embedding import get_embeddings
from app.core.vector_store import VectorStore


COLLECTION_NAME = settings.COLLECTION_NAME
client = VectorStore().client

# 关键词检索
def bm25_search(query: str, topK: int = 5):
    """
    功能：
    BM25 稀疏向量检索，从知识库中召回与查询语句最相关的文本片段

    参数:
        query (str): 用户输入的查询问题/检索关键词
        topK (int, optional): 返回最相关的文本片段数量，默认值为 5

    返回:
        list[dict]: 检索结果列表，每个元素为一个字典，包含单条文本片段的完整信息，字典结构如下：
            fileId (str): 文档唯一标识ID
            fileName (str): 文档原始文件名
            chunkId (str): 文本分块唯一ID
            chunk (str): 知识库中的文本片段内容（包含标题、表格、规则说明等完整文本）

    示例返回:
        [
            {
                "fileId": "40",
                "fileName": "政采云营收确认说明-2026",
                "chunkId": "0",
                "chunk": "# 政采云股份有限公司\n# 2026 年营收确认规则..."
            },
            ...
        ]
    """
    resp = client.search(
        collection_name=COLLECTION_NAME,
        data=[query],
        anns_field='sparse',
        output_fields=["fileId", "fileName", "chunkId", "chunk"],
        limit=topK,
    )
    results = []
    for hits in resp:
        for hit in hits:
            results.append(hit['entity'])
    return results


def vector_search(query: str, topK: int = 5):
    """
    功能：
    基于语义相似度的向量检索，从知识库中召回与查询问题最相关的文本片段

    参数:
        query (str): 用户输入的查询问题
        topK (int, optional): 返回最相关的文本片段数量，默认值为 5

    返回:
        list[dict]: 检索结果列表，每个元素为一个字典，包含单条文本片段的完整信息，字典结构如下：
            fileId (str): 文档唯一标识ID
            fileName (str): 文档原始文件名
            chunkId (str): 文本分块唯一ID
            chunk (str): 知识库中的文本片段内容（包含标题、表格、规则说明等完整文本）

    示例返回:
        [
            {
                "fileId": "40",
                "fileName": "政采云营收确认说明-2026",
                "chunkId": "0",
                "chunk": "# 政采云股份有限公司\n# 2026 年营收确认规则..."
            },
            ...
        ]
    """
    QUERY_VECTORS = get_embeddings([query])
    resp = client.search(
        collection_name=COLLECTION_NAME,
        data=QUERY_VECTORS,
        anns_field='embeddings',
        output_fields=["fileId", "fileName", "chunkId", "chunk"],
        limit=topK,
    )
    results = []
    for hits in resp:
        for hit in hits:
            results.append(hit['entity'])
    return results

# 基于fileId和chunkId精准的搜索文档
def find_chunk_by_id(fileId: str, chunkId: list[str], topK: int = 5):
    """
    功能：
    基于fileId和chunkId精准的搜索文档。

    说明：
    chunkId是有顺序的，chunkId-1是上一个文本分块，int(chunkId)+1是下一个文档分块，当发现vector_search或bm25_search搜索结果中上下文有缺失可以使用精准搜索。

    参数:
        fileId (str): 文件id
        chunkId (list[str]): 文本分块id
        topK (int, optional): 返回最相关的文本片段数量，默认值为 5
    返回:
        list[dict]: 检索结果列表，每个元素为一个字典，包含单条文本片段的完整信息，字典结构如下：
            fileId (str): 文档唯一标识ID
            fileName (str): 文档原始文件名
            chunkId (str): 文本分块唯一ID
            chunk (str): 知识库中的文本片段内容（包含标题、表格、规则说明等完整文本）

    示例返回:
        [
            {
                "fileId": "40",
                "fileName": "政采云营收确认说明-2026",
                "chunkId": "0",
                "chunk": "# 政采云股份有限公司\n# 2026 年营收确认规则..."
            },
            ...
        ]
    """

    milvus_filter = f"(fileId == '{fileId}' && chunkId in {chunkId})"
    results = client.query(
        collection_name=COLLECTION_NAME,
        filter=milvus_filter,
        output_fields=["fileId", "fileName", "chunkId", "chunk"],
        limit=topK
    )

    tmp_list = []
    for hits in results:
        tmp_list.append(hits)

    return tmp_list


if __name__ == "__main__":
    print(find_chunk_by_id(fileId="40", chunkId=["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]))


