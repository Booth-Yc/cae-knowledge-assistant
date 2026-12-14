"""
同义词 / 术语归一化层 —— 提升召回率。

工程问题：纯字符 2-gram 检索无法理解「雅可比不合格」与「Jacobian 低于 0.3 怎么修」
是同一件事。真实知识库系统会用同义词表或语义向量解决；这里用轻量的术语归一化，
在零依赖的前提下显著改善召回，是工程上的折中方案。
"""

# 归一化映射：把各种说法统一到标准术语。键和值都会被展开进检索词。
# 覆盖中英文互译、简称、口语化表达、近义词。
SYNONYM_GROUPS = [
    ("雅可比", "jacobian", "雅克比", "jacobi", "畸变"),
    ("翘曲", "warpage", "翘曲度", "扭曲"),
    ("长宽比", "aspect ratio", "长宽", "宽高比"),
    ("网格", "mesh", "网格划分", "单元"),
    ("几何清理", "geometry cleanup", "几何修复", "清理", "拓扑清理"),
    ("网格无关性", "mesh independence", "网格收敛", "无关性验证"),
    ("求解器", "solver", "求解"),
    ("静力", "static", "静力学", "静力分析"),
    ("模态", "modal", "模态分析", "固有频率"),
    ("后处理", "post processing", "结果处理", "云图", "应力云图"),
    ("收敛", "convergence", "收敛性", "不收敛"),
    ("非线性", "nonlinear", "非线性收敛"),
    ("边界层", "boundary layer", "边界层网格"),
    ("代理模型", "surrogate model", "代理", "降阶模型", "rom"),
    ("知识库", "knowledge base", "知识沉淀", "rag"),
    ("应力", "stress", "最大应力", "应力集中"),
    ("位移", "displacement", "变形", "最大位移"),
    ("报错", "error", "失败", "异常"),
]


def build_synonym_map():
    """构建 词 -> 该词所在组全部变体 的映射（小写）。"""
    mapping = {}
    for group in SYNONYM_GROUPS:
        lowered = [w.lower() for w in group]
        for w in lowered:
            mapping.setdefault(w, set()).update(lowered)
    return mapping


SYNONYM_MAP = build_synonym_map()


def expand_query(query):
    """
    在分词之前对原始查询做同义词扩展。

    工程修复点：中文先做 2-gram 会把「雅可比」切成「雅可/可比」，
    此时再查同义词表（键是完整词）必然匹配不到。必须在分词前，
    用完整词识别同义词组，把该组所有变体拼进查询，再统一分词。
    """
    text = str(query).lower()
    additions = []
    for term, variants in SYNONYM_MAP.items():
        if term in text:
            additions.extend(v for v in variants if v != term and v not in text)
    return (text + " " + " ".join(additions)).strip()


def expand_terms(tokens):
    """兼容旧接口：对已分词的 token 做扩展（对英文整词有效）。"""
    from engine import tokenize
    expanded = list(tokens)
    for tok in tokens:
        for variant in SYNONYM_MAP.get(tok, ()):
            if variant != tok:
                expanded.extend(tokenize(variant))
    return expanded
