"""
单元测试 —— 覆盖检索核心、同义词、配置校验、缓存与边界。

运行：python3 -m unittest discover -s tests -v
"""

import unittest

from config import RetrievalConfig
from engine import KnowledgeBase, load_knowledge, search, tokenize, build_index
from synonyms import expand_query, expand_terms, SYNONYM_MAP


DOCS = [
    {"id": "A", "topic": "网格质量·雅可比", "tags": ["hypermesh", "网格", "jacobian"],
     "question": "雅可比不合格怎么修？", "answer": "检查节点顺序，用 smooth 平滑。"},
    {"id": "B", "topic": "Ansys·收敛", "tags": ["ansys", "收敛", "非线性"],
     "question": "非线性不收敛怎么办？", "answer": "减小载荷步，打开线性搜索。"},
]


class TestConfig(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(RetrievalConfig().top_k, 3)

    def test_rejects_bad_top_k(self):
        with self.assertRaises(ValueError):
            RetrievalConfig(top_k=0)

    def test_rejects_negative_score(self):
        with self.assertRaises(ValueError):
            RetrievalConfig(min_score=-1)


class TestTokenize(unittest.TestCase):
    def test_chinese_bigram(self):
        self.assertIn("网格", tokenize("网格质量"))

    def test_english_word(self):
        self.assertIn("jacobian", tokenize("Jacobian 检查"))

    def test_empty(self):
        self.assertEqual(tokenize(""), [])


class TestSynonyms(unittest.TestCase):
    def test_map_built(self):
        self.assertIn("雅可比", SYNONYM_MAP)
        self.assertIn("jacobian", SYNONYM_MAP["雅可比"])

    def test_expand_adds_variants(self):
        """中文必须在分词前扩展，否则 2-gram 会破坏完整词形。"""
        expanded = expand_query("雅可比")
        self.assertIn("jacobian", expanded)
        self.assertIn("雅克比", expanded)

    def test_expand_no_duplicate_when_present(self):
        expanded = expand_query("jacobian 检查").split()
        self.assertEqual(expanded.count("jacobian"), 1)  # 原始保留一次，不重复追加

    def test_expand_implies_jacobian_match(self):
        """核心：同义词扩展让 '雅可比' 能匹配到只写了 jacobian 的文档。"""
        kb = KnowledgeBase(docs=DOCS)
        hits = kb.search("Jacobian", top_k=1)
        self.assertTrue(hits)
        self.assertEqual(hits[0][0]["id"], "A")


class TestKnowledgeBase(unittest.TestCase):
    def test_load_validation(self):
        with self.assertRaises(ValueError):
            load_knowledge("/nonexistent/kb.json")

    def test_search_basic(self):
        kb = KnowledgeBase(docs=DOCS)
        hits = kb.search("收敛")
        self.assertTrue(hits)
        self.assertEqual(hits[0][0]["id"], "B")

    def test_search_empty_query(self):
        kb = KnowledgeBase(docs=DOCS)
        with self.assertRaises(ValueError):
            kb.search("")

    def test_search_bad_top_k(self):
        kb = KnowledgeBase(docs=DOCS)
        with self.assertRaises(ValueError):
            kb.search("网格", top_k=99)

    def test_index_cached(self):
        """缓存验证：同一对象重建 index 应复用，不必每次重算。"""
        kb = KnowledgeBase(docs=DOCS)
        first_id = id(kb.index)
        kb.search("网格")
        kb.search("收敛")
        self.assertEqual(id(kb.index), first_id)

    def test_build_index_deterministic(self):
        a = build_index(DOCS)
        b = build_index(DOCS)
        self.assertEqual(a["vectors"], b["vectors"])

    def test_relevant_ranking(self):
        kb = KnowledgeBase(docs=DOCS)
        hits = kb.search("节点顺序 平滑", top_k=2)
        self.assertEqual(hits[0][0]["id"], "A")


class TestCompatInterface(unittest.TestCase):
    def test_legacy_search_with_docs(self):
        hits = search("收敛", top_k=1, docs=DOCS)
        self.assertEqual(hits[0][0]["id"], "B")


class TestEnrichedKnowledge(unittest.TestCase):
    """公开数据源接入后的双语知识库测试。"""

    ENRICHED = [
        {"id": "X1", "topic": "疲劳单元选择", "tags": ["fem", "fatigue", "shell"],
         "question": "疲劳分析用壳还是实体？", "answer": "壳单元计算量小。",
         "answer_en": "Shell vs solid elements for a fatigue analysis using FEM; "
                      "shell elements require far less computational work than solids.",
         "source": "Stack Exchange · CC BY-SA 4.0",
         "source_url": "https://engineering.stackexchange.com/q/37488",
         "license": "CC BY-SA 4.0", "source_type": "stackexchange"},
    ]

    def test_english_original_indexed(self):
        """英文正文中的术语（computational work）应能被检索到。"""
        kb = KnowledgeBase(docs=self.ENRICHED)
        hits = kb.search("computational work", top_k=1)
        self.assertTrue(hits)
        self.assertEqual(hits[0][0]["id"], "X1")

    def test_enriched_fields_present(self):
        doc = self.ENRICHED[0]
        for field in ("answer_en", "source", "source_url", "license", "source_type"):
            self.assertIn(field, doc)
            self.assertTrue(doc[field])

    def test_real_kb_scale(self):
        """真实知识库应为 150+ 条且格式合法。"""
        docs = load_knowledge()
        self.assertGreaterEqual(len(docs), 150)
        src_types = {d.get("source_type") for d in docs}
        self.assertIn("stackexchange", src_types)
        self.assertIn("wikipedia", src_types)

    def test_real_kb_bilingual_search(self):
        docs = load_knowledge()
        kb = KnowledgeBase(docs=docs)
        # 中文查询命中中文摘要条目
        cn = kb.search("网格收敛性", top_k=3)
        self.assertTrue(cn)
        # 英文查询命中工程问答
        en = kb.search("nonlinear convergence ansys", top_k=3)
        self.assertTrue(en)


if __name__ == "__main__":
    unittest.main()
