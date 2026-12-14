"""
检索核心 —— 纯 Python 标准库实现中文知识库的自然语言检索。

原理：中文 2-gram 切分 + 字符级 TF-IDF 余弦相似度 + 标签加权 + 同义词扩展。
这是「行业 know-how 产品化」的轻量实现，同时具备工程级查询所需的：
预构建索引缓存（避免重复计算）、输入校验、同义词召回、可测试的分层。

设计取舍见 ARCHITECTURE.md。无第三方依赖、无 API Key。
"""

import json
import math
import os
import re
from collections import Counter

from config import RetrievalConfig
from synonyms import expand_query

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_KB_PATH = os.path.join(HERE, "data", "knowledge.json")

REQUIRED_FIELDS = ("id", "topic", "tags", "question", "answer")


def load_knowledge(path=DEFAULT_KB_PATH):
    """加载并校验知识库。结构错误在加载阶段就暴露，而不是查询时才崩。"""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            docs = json.load(f)
    except FileNotFoundError:
        raise ValueError(f"知识库文件不存在：{path}") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"知识库 JSON 格式错误：{exc}") from None
    if not isinstance(docs, list) or not docs:
        raise ValueError("知识库必须是非空列表")
    for i, d in enumerate(docs):
        missing = [k for k in REQUIRED_FIELDS if k not in d]
        if missing:
            raise ValueError(f"第 {i} 条知识缺少字段：{missing}")
    return docs


def tokenize(text):
    """中文 2-gram + 英文/数字整词。无需分词库。"""
    text = str(text).lower()
    tokens = list(re.findall(r"[a-z0-9]+", text))
    for seg in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(seg) == 1:
            tokens.append(seg)
        for i in range(len(seg) - 1):
            tokens.append(seg[i:i + 2])
    return tokens


def build_index(docs, config=None):
    """为文档集构建 TF-IDF 向量与词表。一次性计算，供多次查询复用。"""
    cfg = config or RetrievalConfig()
    doc_tokens = []
    for d in docs:
        text = " ".join([d["question"], d["topic"], " ".join(d["tags"]), d["answer"]])
        # 英文原文纳入索引：让正文中的专业术语（jacobian、convergence 等）
        # 也能被英文长查询命中，而不只依赖标签。中文摘要仍为主字段。
        if d.get("answer_en"):
            text += " " + d["answer_en"]
        text += " " + " ".join(d["tags"]) * cfg.tag_boost
        doc_tokens.append(tokenize(text))

    n = len(doc_tokens)
    df = Counter()
    for toks in doc_tokens:
        df.update(set(toks))
    idf = {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}

    vectors = []
    for toks in doc_tokens:
        tf = Counter(toks)
        vec = {t: (1 + math.log(c)) * idf.get(t, 1) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append({t: v / norm for t, v in vec.items()})
    return {"vectors": vectors, "idf": idf, "doc_count": n}


class KnowledgeBase:
    """
    带索引缓存的知识库对象。

    工程修复点：原实现每次 search() 都重建整个索引（O(文档总量)），
    在真实知识库（上千条）上会造成明显延迟。这里在初始化时构建一次，
    之后每次查询只算 query 向量并做点积，查询复杂度与文档数线性相关但常数极小。
    """

    def __init__(self, docs=None, kb_path=DEFAULT_KB_PATH, config=None):
        self.config = config or RetrievalConfig.from_env(kb_path)
        path = self.config.kb_path or kb_path
        self.docs = docs if docs is not None else load_knowledge(path)
        self.index = build_index(self.docs, self.config)

    def search(self, query, top_k=None):
        """返回按相关度排序的 [(doc, score), ...]。"""
        cfg = self.config
        k = top_k if top_k is not None else cfg.top_k
        if not isinstance(query, str) or not query.strip():
            raise ValueError("查询内容不能为空")
        if not 1 <= k <= 20:
            raise ValueError(f"top_k 需在 1~20 之间，当前为 {k}")

        # 同义词必须在分词前扩展：中文 2-gram 会破坏完整词形
        expanded_query = expand_query(query) if cfg.use_synonyms else query
        q_tokens = tokenize(expanded_query)
        if not q_tokens:
            return []

        q_tf = Counter(q_tokens)
        idf = self.index["idf"]
        q_vec = {t: (1 + math.log(c)) * idf.get(t, 1) for t, c in q_tf.items()}
        norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        q_vec = {t: v / norm for t, v in q_vec.items()}

        scored = []
        for doc, vec in zip(self.docs, self.index["vectors"]):
            common = set(q_vec) & set(vec)
            sim = sum(q_vec[t] * vec[t] for t in common)
            if sim > cfg.min_score:
                scored.append((doc, sim))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:k]


# 模块级默认实例：延迟构建，兼顾向后兼容与性能
_default_kb = None


def _get_default_kb():
    global _default_kb
    if _default_kb is None:
        _default_kb = KnowledgeBase()
    return _default_kb


def search(query, top_k=3, docs=None):
    """向后兼容的函数式接口。docs 参数保留给旧调用方。"""
    if docs is not None:
        return KnowledgeBase(docs=docs).search(query, top_k=top_k)
    return _get_default_kb().search(query, top_k=top_k)


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "网格质量怎么检查"
    print(f"查询: {q}\n" + "-" * 50)
    for doc, score in search(q):
        print(f"[{doc['id']}] {doc['topic']}  (相关度 {score:.3f})")
        print(f"  Q: {doc['question']}")
        print(f"  A: {doc['answer'][:120]}...")
        print()
