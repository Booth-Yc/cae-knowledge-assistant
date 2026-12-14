# 架构设计文档

> CAE Copilot 的工程化设计说明。面向技术面试官：讲清楚检索原理、性能修复、召回优化与质量保障。

## 1. 分层架构

```
┌──────────────────────────────────────────┐
│  入口层   index.html / server.py / engine.py::__main__
├──────────────────────────────────────────┤
│  生成层   WorkBuddy Cloud SDK             │  cloud.llm.chat.completions.create（流式，model:auto 由网关路由）
├──────────────────────────────────────────┤
│  记忆层   云数据库 qa_memory / qa_correction │  双向反馈：点赞沉淀召回，点踩待人工改进
├──────────────────────────────────────────┤
│  检索层   engine.py::KnowledgeBase        │  search()：query 扩展 → 向量化 → 排序
├──────────────────────────────────────────┤
│  索引层   build_index()                   │  TF-IDF 向量 + IDF 词表（初始化时构建一次）
├──────────────────────────────────────────┤
│  术语层   synonyms.py                     │  查询预处理：同义词/中英互译归一化
├──────────────────────────────────────────┤
│  配置层   config.py                       │  top_k / 阈值 / 开关 + 校验
└──────────────────────────────────────────┘
```

生成层与记忆层只在**在线版**启用；本地离线版（GitHub Pages / `python3 server.py`）只跑到检索层，同为可用形态。

## 2. 检索原理

中文没有天然分词边界，采用**字符 2-gram**：「网格质量」→「网格/格质/质量」。配合英文整词，构建 TF-IDF 向量，查询时算余弦相似度。标签词重复加权，让专业术语命中更容易。全程零依赖、无需 API Key。

## 3. 两个真实的工程修复

### 修复一：索引缓存（性能）

原实现每次 `search()` 都调用 `build_index()` 重建整个索引。在 12 条 demo 数据上看不出来，但在真实知识库（上千条）上每次查询都要重新扫全库计算，延迟明显。

改造后 `KnowledgeBase` 在初始化时构建一次索引，后续查询复用。实测：1000 次查询耗时 0.03 秒。这是从「能跑」到「能用」的关键一步。

### 修复二：同义词扩展（召回）

纯字符匹配无法理解「雅可比不合格」与「jacobian 低于 0.3」是同一件事。

第一个版本的同义词扩展有 bug：先分词再查映射，但中文 2-gram 已把「雅可比」切成「雅可/可比」，匹配不到完整词键。修复为**在分词前**用完整词做归一化，把同义词组所有变体拼进查询再统一分词。

一个容易忽略的细节：英文 token 是整词，中文是 2-gram，同义词处理的时机必须不同——这个 bug 只有写了针对性测试（`expand_query` 的中文用例）才会暴露。

## 4. 知识库数据流水线

知识库从 12 条手工条目扩展为 168 条可追溯条目，采用四步可重复执行的数据流水线（脚本均在 `scripts/`）：

```
① fetch_sources.py     Stack Exchange API（engineering / scicomp，按 CAE 标签批量拉取高赞问答）
                     + Wikipedia API（有限元/网格/单元概念）
        ↓  215 条工程问答 + 16 条百科概念（raw_knowledge.json，含 URL 与 CC BY-SA 署名）
② filter_relevance.py  关键词加权打分，剔除与 CAE 无关的日常机械问题
        ↓  140 条 CAE 核心条目（filtered_knowledge.json）
③ summaries.py         逐条精读英文原文，人工提炼中文主题/问题/要点摘要
        ↓
④ build_kb.py          合并 12 手工 + 140 问答 + 16 百科 → knowledge.json（168 条，389 KB）
```

**关键设计决策**：

- **为什么不用运行时 API**：GitHub Pages 是静态站，浏览器直连 Stack Exchange 会遇跨域、限流、掉线。改为「离线抓取 + 清洗固化」，线上零外部依赖，加载 0.69 秒。
- **为什么要相关性过滤**：`mechanical-engineering` 大标签混入大量跑题内容（铁路电缆、门铰链），会稀释知识库专业性。按有限元/网格/应力/仿真关键词打分筛选后，留下的全是真实仿真问题。
- **为什么要中英双版**：中文摘要面向 HR 与中文用户，英文原文面向技术面试官深度核验，两者通过 `answer_en` / `source_url` / `license` 字段共存，检索索引同时纳入双语文本。
- **合规**：所有外部内容保留原作者出处链接与 CC BY-SA 署名，不洗稿、不篡改原意。

## 5. 质量保障

| 手段 | 落地 | 解决的问题 |
|---|---|---|
| 知识库结构校验 | `load_knowledge()` | 缺字段/坏 JSON 在加载阶段报错 |
| 查询输入校验 | `KnowledgeBase.search()` | 空查询、非法 top_k 不给错误结果 |
| 纯函数索引 | `build_index()` | 相同文档必得相同向量，可确定性测试 |
| 向后兼容接口 | `search(query, docs=...)` | 旧调用方无需改动 |
| 单元测试 | 22 例 | 覆盖分词/同义词/缓存/校验/排序/兼容性/双语检索/大规模数据 |
| CI | 多版本 Python 自动回归 | 改动不破坏既有行为 |

## 6. 在线版：RAG 链路与反馈闭环

在线版在检索层之上接了生成层和记忆层，构成完整 RAG：

```
提问 → 本地检索 top5（依据） → 拼 context + system prompt
     → cloud.llm.chat.completions.create(stream:true)
     → SSE 流式渲染答案 → 用户点「有帮助」
     → insert qa_memory → 下次启动 loadMemory() 并入检索池
```

**模型接入**：前端传 `model:'auto'`，运行时 `cloud.llm.models.list()` 取首个可用模型（即 `auto` 本身）；具体模型由云端网关路由，**代码不绑定单一厂商**。路由会随平台策略漂移——2026-12-14 实测 `hy4-flash-free`（腾讯混元 Flash），2026-12-15 连问 3 题均为 `deepseek-v4.1-flash`（读 SSE 首包 `model` 字段）。故文档不写死型号；目录含腾讯混元 Hy4 系列、DeepSeek、GLM、Kimi、MiniMax 等，显式指定 `model` 可固定厂商。`publishableKey` 公开在前端，靠 Origin 校验，本身无权限；访客调用消耗应用背后额度，无需 API Key。SDK 固定版本 `0.1.4-dev.7a7e653.202612091055`，防止 `@dev` 漂移。

**记忆存储**：WorkBuddy 云数据库（应用 `wbapp_it98V33E1QJS2XsbvPp52k`），两张表。建表时 `owner_id` 最初用 `DEFAULT auth.uid()`，匿名用户 uid 为 null 触发 NOT NULL 失败，改 `DEFAULT 'anonymous'` 修复。RLS 策略：公开读 + anon 可 insert/update（带长度校验）。

- `qa_memory`（正向反馈）：`{question, answer, source_ids, helpful}`，点「👍」写入，启动时并入检索池。
- `qa_correction`（负向反馈）：`{question, wrong_answer, source_ids, status}`，点「👎」写入，`status` 默认 `open`。INSERT 策略校验 `owner_id='anonymous'` 防伪造 + question/wrong_answer 长度上限。错误答案不进检索池，待维护者人工核对后改 `resolved`——避免错误答案污染知识库，是"人把关"的取舍。

**降级策略**（三层）：SDK 加载失败 → `aiReady=false`，纯检索；模型调用失败 → `describeAIError()` 把网关错误码翻译成中文提示并自动重试一次，仍失败提供「重试生成」按钮、保留检索结果；用户点「停止」→ AbortController 中断，保留已生成内容。

**线上地址**：`https://cae-copilot-ai.app.workbuddy.host/?sharecode=SD5NS6R2EC`（裸链 403）。

## 7. 扩展点

- **更大规模知识库**：当前 TF-IDF 是稠密字典，上千条仍可用；上万条可换倒排索引，检索层接口不变。
- **真语义检索**：接入 embedding 模型替换 `tokenize` + TF-IDF，同义词层可保留作为兜底。
- **多轮对话**：当前为单轮问答，可加会话上下文管理。
- **负反馈自动处理**：`qa_correction` 目前靠人工核对，可加看板 + 批量补知识流程。
- **知识来源自动化**：`load_knowledge()` 改为从 Markdown/Confluence 抽取，结构校验逻辑复用。
- **多路召回融合**：关键词分 + 标签分 + 同义词分加权，排序层集中可调。

## 8. 设计取舍

**坚持零依赖**：不引入 jieba / scikit-learn。代价是分词与向量化自己写，收益是克隆即用、任何环境都能跑，且能清楚展示底层原理——对展示「把复杂问题用最轻手段解决」的能力更合适。

**模型不绑定厂商**：生成层只传 `model:'auto'`，由云端网关路由，不硬编码 `hy4std` / `hy4flash-free` 等具体型号。收益是平台换模型无需发版、多模型池本身构成一层容灾、免维护且零额外成本；代价是不保证具体落到哪个模型、答案效果不完全恒定（实测 2026-12-14 为混元 Flash，2026-12-15 为 DeepSeek-V4.1-Flash）。因此文档只记录「机制 + 带日期的观测」而不写死型号，前端标签也如实显示 `model: Auto`。若将来对厂商或效果有硬性要求，只需把 `model` 改为显式 ID，其余链路（检索、上下文拼装、流式渲染、失败重试与降级）完全不用动——把不确定性收口到一个参数上，是这一层的刻意设计。
