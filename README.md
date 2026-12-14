# CAE Copilot · 仿真知识助手

> 把资深工程师脑子里的经验，沉淀成人人可查的知识库。一个零依赖的检索增强（RAG）最小实现。

一个用自然语言查询仿真工程经验的问答工具：输入「六面体网格雅可比不合格怎么办」，即刻返回对应的判据、阈值和处理步骤。整个项目**只用了 Python 标准库和原生前端**，不需要安装任何第三方包、不需要 API Key，克隆下来就能跑。

## 为什么做这个

在 CAE 仿真工作里，大量知识是「经验性的」——网格质量阈值怎么取、非线性不收敛先查什么、后处理怎么判断结果可信——这些通常存在资深工程师的脑子里，或者散落在各种文档里。新人要么反复问人，要么踩坑试错。

这个项目把这类经验结构化为「问题—判据—处理方法」的知识条目，再用轻量检索让使用者用自然语言就能查到。**它验证的是一个思路：行业 know-how 可以被产品化，成为可复用、可检索、可沉淀的资产。**

## 功能

- 自然语言检索工程知识（中文无需分词库，采用字符 2-gram）
- 相关问题按相关度排序，附带判据、阈值、处理步骤
- 知识库外置为 JSON，可随时增补条目
- 命令行检索 + 浏览器交互界面两种使用方式

## 快速开始

**命令行检索**（最快，零配置）：

```bash
python3 engine.py "六面体网格雅可比不合格怎么办"
python3 engine.py "非线性分析不收敛怎么排查"
```

**浏览器交互界面**：

```bash
python3 server.py
# 打开 http://localhost:8000
```

无需 `pip install`，无需 `.env`，无需 API Key。

## 知识库覆盖

**168 条条目**，来自三个可追溯的数据源：

| 来源 | 条数 | 内容 | 授权 |
|---|---|---|---|
| CAE 工程实践手搓条目 | 12 | HyperMesh 前处理、网格质量判据、Ansys 求解、后处理、AI+仿真 | 原创整理 |
| Stack Exchange 真实工程问答 | 140 | 高赞问答：Shell vs Solid 单元、收敛排查、网格无关性、疲劳、扭转常数等 | CC BY-SA |
| Wikipedia 有限元概念 | 16 | 有限元方法、网格生成、单元类型等系统概念 | CC BY-SA |

每条外部来源都保留**中文摘要 + 英文原文 + 出处链接 + 授权署名**——中文读者看摘要，技术面试官可以展开英文原文深读，并点击原帖核对。这不是「看起来多」的堆量：抓取后经过 CAE 相关性打分过滤，剔除了铁路电缆、门铰链等跑题的日常机械问题，只保留真正涉及有限元、网格、应力、仿真的条目。

知识库外置为 `data/knowledge.json`（389 KB），格式清晰、可持续增补。数据血缘完整可追溯：抓取 → 过滤 → 中文摘要 → 合并四步脚本都在 `scripts/` 里，可重复执行。

## 技术实现

```
用户问题
   ↓  tokenize（英文整词 + 中文 2-gram）
查询向量（TF-IDF，L2 归一化）
   ↓  余弦相似度
知识库向量（问题 + 主题 + 标签×2 + 答案）
   ↓  排序 + 阈值过滤
Top-3 相关条目
```

- **分词**：中文字符 2-gram，绕开分词库依赖，对专业术语召回效果好
- **权重**：标签重复计权，让主题词命中更容易
- **相似度**：TF-IDF + 余弦，纯 Python 实现（`engine.py`）
- **同义词扩展**：分词前做术语归一化，「雅可比」可命中「jacobian」（`synonyms.py`）
- **索引缓存**：初始化构建一次，多次查询复用（实测 1000 次查询 0.03 秒）
- **前端**：同一套算法用 JavaScript 复刻（`index.html`），做到纯静态也能演示

## 项目结构

```
cae-knowledge-assistant/
├── engine.py              # 检索核心 + KnowledgeBase（索引缓存）+ CLI
├── config.py              # 配置层（参数集中 + 校验 + 环境变量覆盖）
├── synonyms.py            # 术语归一化层（同义词 / 中英互译）
├── server.py              # 零依赖本地服务器
├── index.html             # 交互界面（含 JS 版检索）
├── data/
│   ├── knowledge.json          # 最终知识库（168 条，带结构校验）
│   ├── knowledge_seed.json     # 原始 12 条手工条目（重建基线）
│   ├── raw_knowledge.json      # Stack Exchange / Wikipedia 原始抓取
│   └── filtered_knowledge.json # CAE 相关性过滤后数据
├── scripts/
│   ├── fetch_sources.py        # ① 抓取公开数据源
│   ├── filter_relevance.py     # ② CAE 相关性打分过滤
│   ├── summaries.py            # ③ 140 条中文摘要（人工精读提炼）
│   └── build_kb.py             # ④ 合并生成 knowledge.json
├── tests/test_engine.py   # 22 个单元测试
├── .github/workflows/ci.yml
├── ARCHITECTURE.md        # 架构设计文档
└── README.md
```

### 重建知识库

```bash
python3 scripts/fetch_sources.py      # 抓取（需联网，消耗 Stack Exchange API 配额）
python3 scripts/filter_relevance.py   # 过滤
python3 scripts/build_kb.py           # 合并（依赖 scripts/summaries.py 的中文摘要）
```

## 测试与质量

```bash
python3 -m unittest discover -s tests -v   # 22 个单元测试（含双语检索、大规模数据校验）
python3 engine.py "网格质量怎么检查"        # CLI 冒烟
CAE_TOP_K=5 python3 engine.py "雅可比"      # 配置化：环境变量覆盖参数
```

设计细节、性能修复与扩展点见 `ARCHITECTURE.md`。

## 可扩展方向

- 接入 LLM 做答案生成与多轮追问（现为检索式）
- 真语义检索：embedding 替换 TF-IDF，同义词层保留兜底
- 增加数据源：更多 Stack Exchange 站点、GitHub Issues、企业内部文档
- 上万条可换倒排索引（如 Whoosh），检索层接口不变
- 加入用户反馈闭环：解决的问答回流进知识库
- 封装为企业内部的知识助手（对接 Confluence / 内部文档）

---

*本项目用于展示工程背景 + AI 应用能力，并演示生产级工程素养（分层、缓存、测试、配置、校验、可追溯的数据流水线）。原创条目整理自 CAE 工程实践；外部条目来自 Stack Exchange 与 Wikipedia，均遵循 CC BY-SA 授权并标注出处，仅供学习参考。*
