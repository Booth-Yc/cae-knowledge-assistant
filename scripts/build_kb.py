#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
合并生成最终知识库 data/knowledge.json。

来源三部分：
  1. 原有 12 条手工精编条目（data/knowledge_seed.json 备份）
  2. filtered_knowledge.json 中 140 条 Stack Exchange 工程问答（中文摘要 + 英文原文）
  3. Wikipedia 中文概念条目（本身中文，无需摘要）

输出条目统一字段：
  id, topic, tags, question, answer(中文), answer_en(英文原文,可选),
  source(署名文字), source_url(可点击链接,可选), license, source_type
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from summaries import SUMMARIES

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
SEED = os.path.join(DATA_DIR, "knowledge_seed.json")
FILTERED = os.path.join(DATA_DIR, "filtered_knowledge.json")
OUT = os.path.join(DATA_DIR, "knowledge.json")


def make_source_label(rec):
    """生成中文署名文字。"""
    stype = rec.get("source_type")
    if stype == "stackexchange":
        site = "Stack Exchange 工程" if rec.get("site") == "engineering" else "SciComp"
        return f"{site}问答 · CC BY-SA 4.0 · 答主高赞回答"
    if stype == "wikipedia":
        return "维基百科 · CC BY-SA 4.0"
    return rec.get("source", "整理自 CAE 工程实践")


def main():
    seed = json.load(open(SEED, encoding="utf-8"))
    filtered = json.load(open(FILTERED, encoding="utf-8"))

    # 1. 原 12 条：补 source_type 字段，其余保持
    out = []
    for rec in seed:
        r = dict(rec)
        r.setdefault("source_type", "curated")
        r.setdefault("license", "整理自工程实践")
        out.append(r)

    # 2. Stack Exchange 140 条
    for rec in filtered["relevant"]:
        s = SUMMARIES[rec["id"]]
        out.append({
            "id": rec["id"],
            "topic": s["topic_cn"],
            "tags": rec["tags"][:8],  # 保留英文标签，利于英文术语检索
            "question": s["question_cn"],
            "answer": s["answer_cn"],
            "answer_en": rec["answer"][:4000],  # 英文原文（截断过长者）
            "source": make_source_label(rec),
            "source_url": rec["source_url"],
            "license": rec["license"],
            "source_type": "stackexchange",
            "score": rec["answer_score"],
        })

    # 3. Wikipedia 概念条目（本身中文）
    for rec in filtered["wikipedia"]:
        out.append({
            "id": rec["id"],
            "topic": rec["title"],
            "tags": rec["tags"] + ["有限元", "概念"],
            "question": rec["question"],
            "answer": rec["answer"],
            "source": make_source_label(rec),
            "source_url": rec["source_url"],
            "license": rec["license"],
            "source_type": "wikipedia",
        })

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    sizes = {}
    for r in out:
        sizes[r.get("source_type", "?")] = sizes.get(r.get("source_type", "?"), 0) + 1
    print(f"已生成 {OUT}")
    print(f"总条目: {len(out)}")
    print(f"来源分布: {sizes}")
    print(f"文件体积: {os.path.getsize(OUT) / 1024:.1f} KB")


if __name__ == "__main__":
    main()
