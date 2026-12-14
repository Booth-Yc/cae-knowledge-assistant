#!/usr/bin/env python3
"""
从公开数据源抓取 CAE/FEA 知识，清洗后输出为结构化原始数据 raw_knowledge.json。

数据源（均为公开、可署名使用）：
  - Stack Exchange (engineering / scicomp)：真实工程师问答，CC BY-SA 授权
  - Wikipedia (中文)：有限元概念条目，CC BY-SA 授权

设计原则：
  - 只用 Python 标准库，保持项目零依赖
  - 按 tag 检索批量拉取，节省 API 配额（匿名 300/天）
  - HTML 用标准库 html.parser 清洗，不引第三方
  - 保留 source_url + license，满足署名要求
"""
import gzip
import json
import os
import re
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser

OUT_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "raw_knowledge.json")
UA = "CAE-Copilot-KnowledgeFetch/1.0 (educational portfolio; github.com/Booth-Yc)"

# 按 tag 检索：每个 (site, tag) 拉高赞问题，覆盖面远大于关键词搜索
TAG_TARGETS = [
    ("engineering", "finite-element-method"),
    ("engineering", "meshing"),
    ("engineering", "ansys"),
    ("engineering", "abaqus"),
    ("engineering", "solid-mechanics"),
    ("engineering", "structural-analysis"),
    ("engineering", "finite-element"),
    ("engineering", "stress-strain"),
    ("engineering", "mechanical-engineering"),
    ("scicomp", "finite-element-method"),
    ("scicomp", "mesh-generation"),
    ("scicomp", "numerical-methods"),
]

WIKI_TITLES = [
    "有限元素法", "有限元分析", "NASTRAN", "Femap", "雅可比矩阵",
    "應力", "应变", "弹性模量", "泊松比", "计算力学", "结构分析",
    "计算机辅助设计", "断裂力学", "疲勞", "挫曲", "黏彈性", "塑性",
    "有限差分法", "计算流体力学", "多物理场", "杨氏模量", "剪切模量",
]


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag in ("p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "pre"):
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("• ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        if tag in ("p", "div", "li", "tr", "pre"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

    def text(self):
        raw = "".join(self.parts).replace("\xa0", " ")
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
        return "\n".join(ln for ln in lines if ln).strip()


def html_to_text(html):
    p = TextExtractor()
    try:
        p.feed(html)
        return p.text()
    except Exception:
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def http_get(url, retries=3):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Encoding": "gzip", "Accept": "application/json",
    })
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data.decode("utf-8", "replace")
        except Exception as exc:
            if attempt == retries - 1:
                print(f"  [!] 请求失败 {url[:70]}: {exc}")
                return None
            time.sleep(2 * (attempt + 1))
    return None


def se_questions_by_tag(site, tag, pagesize=40):
    """按 tag 取高赞问题（含正文）。"""
    params = urllib.parse.urlencode({
        "order": "desc", "sort": "votes", "tagged": tag,
        "site": site, "pagesize": pagesize, "filter": "withbody",
    })
    txt = http_get(f"https://api.stackexchange.com/2.3/questions?{params}")
    if not txt:
        return []
    try:
        return json.loads(txt).get("items", [])
    except Exception:
        return []


def se_answers(question_ids, site):
    if not question_ids:
        return {}
    chunks = [question_ids[i:i + 40] for i in range(0, len(question_ids), 40)]
    result = {}
    for chunk in chunks:
        ids = ";".join(str(i) for i in chunk)
        params = urllib.parse.urlencode({
            "order": "desc", "sort": "votes", "site": site,
            "filter": "withbody", "pagesize": 100,
        })
        txt = http_get(f"https://api.stackexchange.com/2.3/questions/{ids}/answers?{params}")
        if txt:
            try:
                for ans in json.loads(txt).get("items", []):
                    result.setdefault(ans["question_id"], []).append(ans)
            except Exception:
                pass
        time.sleep(0.25)
    return result


def wiki_extract(title):
    params = urllib.parse.urlencode({
        "action": "query", "prop": "extracts", "exintro": 1,
        "explaintext": 1, "redirects": 1, "titles": title, "format": "json",
    })
    txt = http_get(f"https://zh.wikipedia.org/w/api.php?{params}")
    if not txt:
        return None
    try:
        for _, page in json.loads(txt)["query"]["pages"].items():
            if "missing" in page:
                return None
            return {"title": page.get("title", title), "extract": page.get("extract", "")}
    except Exception:
        return None


def main():
    print("=" * 64)
    print("Stack Exchange 按 tag 批量抓取")
    print("=" * 64)
    questions = {}
    for site, tag in TAG_TARGETS:
        items = se_questions_by_tag(site, tag, pagesize=40)
        got = 0
        for it in items:
            qid = it["question_id"]
            if qid not in questions and it.get("answer_count", 0) >= 1 and it.get("score", 0) >= 0:
                questions[qid] = {
                    "qid": qid, "site": site, "title": it["title"],
                    "body": it.get("body", ""), "score": it.get("score", 0),
                    "tags": it.get("tags", []), "link": it.get("link", ""),
                }
                got += 1
        print(f"  [{site:11s}] #{tag:24s} -> {got:2d} 新题 (累计 {len(questions)})")
        time.sleep(0.2)

    # 按站点分组取答案（答案端点必须指定正确站点）
    by_site = {}
    for qid, q in questions.items():
        by_site.setdefault(q["site"], []).append(qid)

    answers_map = {}
    for site, qids in by_site.items():
        print(f"\n  取 {site} 站 {len(qids)} 题的答案...")
        answers_map.update(se_answers(qids, site))

    se_records = []
    for qid, q in questions.items():
        ans_list = answers_map.get(qid, [])
        if not ans_list:
            continue
        best = max(ans_list, key=lambda a: a.get("score", 0))
        if best.get("score", 0) < 1:
            continue
        answer_text = html_to_text(best.get("body", ""))
        if len(answer_text) < 80:  # 过滤过短答案
            continue
        se_records.append({
            "source_type": "stackexchange",
            "id": f"SE-{q['site'][:3].upper()}-{qid}",
            "title": html_to_text(q["title"]),
            "question": html_to_text(q["body"]),
            "answer": answer_text,
            "answer_score": best.get("score", 0),
            "question_score": q["score"],
            "tags": q["tags"],
            "source_url": q["link"] or best.get("link", ""),
            "license": "CC BY-SA 4.0",
            "site": q["site"],
        })
    se_records.sort(key=lambda r: (r["answer_score"], r["question_score"]), reverse=True)
    print(f"\nStack Exchange 有效问答: {len(se_records)} 条")

    print("\n" + "=" * 64)
    print("Wikipedia 中文概念抓取")
    print("=" * 64)
    wiki_records = []
    seen_titles = set()
    for title in WIKI_TITLES:
        r = wiki_extract(title)
        if r and r.get("extract") and len(r["extract"]) >= 60:
            if r["title"] in seen_titles:
                continue
            seen_titles.add(r["title"])
            wiki_records.append({
                "source_type": "wikipedia",
                "id": "WIKI-" + re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-"),
                "title": r["title"],
                "question": f"{r['title']}是什么？有哪些关键概念？",
                "answer": r["extract"][:2500],
                "tags": [r["title"]],
                "source_url": "https://zh.wikipedia.org/wiki/" + urllib.parse.quote(r["title"]),
                "license": "CC BY-SA 4.0",
            })
            print(f"  ✓ {r['title']}: {len(r['extract'])} 字")
        else:
            print(f"  - {title}: 无条目或过短")
        time.sleep(0.35)

    payload = {
        "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "stackexchange": se_records,
        "wikipedia": wiki_records,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"\n已写入 {OUT_PATH}")
    print(f"  Stack Exchange: {len(se_records)} 条")
    print(f"  Wikipedia: {len(wiki_records)} 条")


if __name__ == "__main__":
    main()
