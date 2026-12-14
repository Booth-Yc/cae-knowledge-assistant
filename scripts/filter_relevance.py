#!/usr/bin/env python3
"""
对 raw_knowledge.json 做 CAE 相关性过滤与分级。

逻辑：
  - 用「标题 + 标签 + 答案正文」中的 CAE 术语命中数打分
  - 强相关标签（finite-element-method / meshing / ansys / abaqus 等）加权高
  - 过滤掉纯机械常识（铁路、液压、门铰链等与仿真无关的条目）
  - 输出 filtered_knowledge.json，含 relevance 分数与 CAE 关键词命中
"""
import json
import os
import re

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
RAW = os.path.join(DATA_DIR, "raw_knowledge.json")
OUT = os.path.join(DATA_DIR, "filtered_knowledge.json")

# 强相关标签：命中即高分
STRONG_TAGS = {
    "finite-element-method", "finite-element", "fem", "fea", "meshing", "mesh",
    "mesh-generation", "ansys", "ansys-workbench", "ansys-apdl", "abaqus",
    "solid-mechanics", "structural-analysis", "stress-strain", "stresses",
    "computational-mechanics", "computational-geometry", "nastran", "comsol",
    "cfd", "computational-fluid-dynamics", "heat-transfer", "thermoelasticity",
    "contact-mechanics", "plasticity", "fatigue", "buckling", "vibration",
}

# CAE 术语：正文中命中计数
CAE_TERMS = [
    "finite element", "fem", "fea", "mesh", "meshing", "element", "node",
    "stiffness", "matrix", "boundary condition", "constraint", "load",
    "stress", "strain", "displacement", "deformation", "elastic", "plastic",
    "yield", "von mises", "jacobian", "convergence", "nonlinear", "linear",
    "solver", "simulation", "cantilever", "beam", "shell", "solid",
    "tetrahedral", "hexahedral", "quadrilateral", "triangul", "refinement",
    "singularity", "contact", "buckling", "fatigue", "vibration", "modal",
    "eigenvalue", "thermal", "heat transfer", "partition", "submodel",
    "degree of freedom", "dof", "shape function", "gauss", "integration point",
    "poisson", "young's modulus", "tensor", "traction", "nodal", "postprocess",
]

# 明显的非 CAE 话题：命中则降权
OFF_TOPIC = [
    "railway", "railroad", "tank car", "hydraulic fluid", "door hinge",
    "electrical wire", "catenary", "air brake", "screw hole", "car engine",
]


def relevance_score(rec):
    text = (rec.get("title", "") + " " + rec.get("question", "") + " " +
            rec.get("answer", "")).lower()
    tags = [t.lower() for t in rec.get("tags", [])]

    score = 0
    # 标签强相关
    strong_hits = [t for t in tags if t in STRONG_TAGS]
    score += len(strong_hits) * 6

    # 正文术语命中（去重计数）
    term_hits = set()
    for term in CAE_TERMS:
        if term in text:
            term_hits.add(term)
    score += min(len(term_hits), 12) * 2

    # 答案是否讲仿真方法（而非纯日常现象）
    for kw in ["finite element analysis", "fea ", "fem ", "mesh", "solver",
               "simulation", "boundary condition", "stiffness matrix"]:
        if kw in rec.get("answer", "").lower():
            score += 3

    # 离题降权
    for kw in OFF_TOPIC:
        if kw in rec.get("title", "").lower():
            score -= 10

    return score, sorted(term_hits)


def main():
    raw = json.load(open(RAW, encoding="utf-8"))
    scored = []
    for rec in raw["stackexchange"]:
        s, hits = relevance_score(rec)
        rec2 = dict(rec)
        rec2["relevance"] = s
        rec2["term_hits"] = hits
        scored.append(rec2)

    # 阈值：分数 >= 14 视为 CAE 相关（约等于 2 个强标签 或 1 强标签+若干术语）
    relevant = [r for r in scored if r["relevance"] >= 14]
    relevant.sort(key=lambda r: (r["relevance"], r["answer_score"]), reverse=True)

    print(f"原始 {len(scored)} 条 -> CAE 相关 {len(relevant)} 条")
    print(f"\n分数分布: >=40: {sum(1 for r in relevant if r['relevance']>=40)} | "
          f"20-39: {sum(1 for r in relevant if 20<=r['relevance']<40)} | "
          f"14-19: {sum(1 for r in relevant if 14<=r['relevance']<20)}")
    print("\n前 15 条高分条目:")
    for r in relevant[:15]:
        print(f"  [{r['relevance']:3d}] {r['title'][:68]}")

    # 检查被过滤掉的，确认没误杀
    dropped = [r for r in scored if r["relevance"] < 14]
    print(f"\n被过滤 {len(dropped)} 条，抽样 8 条确认:")
    for r in dropped[:8]:
        print(f"  [{r['relevance']:3d}] {r['title'][:68]}")

    out = {
        "fetched_at": raw["fetched_at"],
        "relevant": relevant,
        "wikipedia": raw["wikipedia"],
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\n已写入 {OUT}")


if __name__ == "__main__":
    main()
