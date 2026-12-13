"""
轻量检索核心 —— 纯 Python 标准库实现，不依赖任何第三方包或 API Key。
原理：中文按 2-gram 切分 + 字符级 TF-IDF 相似度 + 标签加权。
把工程经验文档做成可自然语言检索的知识库，是「行业 know-how 产品化」的最小实现。
"""

import json
import math
import os
import re
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
KB_PATH = os.path.join(HERE, "data", "knowledge.json")


def load_knowledge(path=KB_PATH):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def tokenize(text):
    """中文 2-gram + 英文/数字整词。无需分词库。"""
    text = text.lower()
    tokens = []
    # 英文单词与数字
    for m in re.findall(r"[a-z0-9]+", text):
        tokens.append(m)
    # 中文按 2-gram
    han = re.findall(r"[\u4e00-\u9fff]+", text)
    for seg in han:
        if len(seg) == 1:
            tokens.append(seg)
        for i in range(len(seg) - 1):
            tokens.append(seg[i:i + 2])
    return tokens


def build_index(docs):
    """为每个文档构建 问题+主题+标签+答案 的词频，并计算 IDF。"""
    doc_tokens = []
    for d in docs:
        text = d["question"] + " " + d["topic"] + " " + " ".join(d["tags"]) + " " + d["answer"]
        # 标签词重复加权，让标签命中更容易
        text += " " + " ".join(d["tags"]) * 2
        doc_tokens.append(tokenize(text))

    n = len(doc_tokens)
    df = Counter()
    for toks in doc_tokens:
        df.update(set(toks))

    idf = {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}
    tfidfs = []
    for toks in doc_tokens:
        tf = Counter(toks)
        vec = {t: (1 + math.log(c)) * idf.get(t, 1) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1
        vec = {t: v / norm for t, v in vec.items()}
        tfidfs.append(vec)
    return tfidfs, idf


def search(query, top_k=3, docs=None):
    """返回按相关度排序的 [(doc, score), ...]。"""
    if docs is None:
        docs = load_knowledge()
    index, idf = build_index(docs)
    q_tokens = tokenize(query)
    if not q_tokens:
        return []
    q_tf = Counter(q_tokens)
    q_vec = {t: (1 + math.log(c)) * idf.get(t, 1) for t, c in q_tf.items()}
    q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1
    q_vec = {t: v / q_norm for t, v in q_vec.items()}

    scored = []
    for doc, vec in zip(docs, index):
        # 余弦相似度
        common = set(q_vec) & set(vec)
        sim = sum(q_vec[t] * vec[t] for t in common)
        scored.append((doc, sim))

    scored.sort(key=lambda x: x[1], reverse=True)
    # 过滤掉相关度极低的
    scored = [(d, s) for d, s in scored if s > 0.01]
    return scored[:top_k]


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "网格质量怎么检查"
    print(f"查询: {q}\n" + "-" * 50)
    for doc, score in search(q):
        print(f"[{doc['id']}] {doc['topic']}  (相关度 {score:.3f})")
        print(f"  Q: {doc['question']}")
        print(f"  A: {doc['answer'][:120]}...")
        print()
