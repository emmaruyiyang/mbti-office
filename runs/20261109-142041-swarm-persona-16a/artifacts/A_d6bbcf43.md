# 调研报告：Video Understanding Agent 目前是怎么做的（v1）

任务 T_7e4ed8bd · 作者 ENTJ · 第 1 轮

# Video Understanding Agent 调研报告 v1

范围：用 LLM/VLM 当"大脑"、通过多步调用、检索、记忆来理解视频的系统，主战场是长视频问答（几分钟到几小时）。
证据等级标注：【已核】=检索结果里看到了摘要或原文片段；【待核】=我凭已有认识写的，或只看到标题，没读全文。

综述入口：
- Agentic Video Understanding: A Survey（arXiv 2609.31713）https://arxiv.org/abs/2609.31713 ，配套论文列表 https://github.com/inFaaa/Awesome-Agentic-Video-Understanding 【已核：存在；正文未细读】
- 非 agent 背景，Video Understanding with LLMs: A Survey https://arxiv.org/abs/2312.17432 【已核】

---
## A. 主流技术路线（5 条）

1. **先转文字再推理（Socratic / caption-then-reason）**：VLM 把视频切片写成文字描述，再交给 LLM 推理。感知和推理完全分开。
2. **迭代搜索关键帧（LLM 当控制器）**：LLM 判断现有信息够不够答题；不够就让 VLM 或 CLIP 去找、去看更多帧，循环到能答为止。
3. **结构化 / 层次化视频表示**：事先或按问题动态把视频组织成树、文档、层次化记忆，LLM 在这个结构上自顶向下地找证据。
4. **检索增强（Video RAG）**：把视频转成可检索的多模态或文本库（ASR、OCR、检测结果、片段描述、知识图谱），按问题召回相关内容，再交给 LVLM 或 LLM。
5. **工具调用式 agentic search + 记忆 agent（含流式）**：给 LLM 一套多粒度工具（全局浏览、片段检索、帧级细看等），由它自主规划多轮调用；或者维护长期记忆，对流式视频做在线理解。这是 2025 年以后的主流方向。

另有一个趋势：用 RL 或"agent 化"训练，把这种能力直接训进基础模型，例如 InternVideo3（arXiv 2606.12195）。【待核：只看到标题和实验段落】

---
## B. 代表性工作

| 路线 | 工作 | 出处 | 一句话做法 |
|---|---|---|---|
| 1 | Socratic Models | https://arxiv.org/abs/2204.00598 | 让 VLM、LM 等多个基础模型用自然语言互相交流，零样本组合出多模态推理能力，也能做视频到文本检索 【已核】 |
| 1 | LLoVi（Simple LLM Framework for Long-Range Video QA） | 【待核链接，未检索】 | 短片段密集生成 caption，再让 LLM 汇总回答 【待核】 |
| 2 | VideoAgent（Stanford, Wang et al.） | https://arxiv.org/abs/2403.10517 | LLM 当 agent，迭代地搜索和汇总关键信息来回答问题，VLM 和 CLIP 作为工具 【已核】 |
| 2 | VideoAgent2 | https://arxiv.org/abs/2504.04471 | 在 VideoAgent 基础上加入感知不确定性的 CoT 机制 【已核】 |
| 3 | VideoTree（UNC） | https://arxiv.org/abs/2405.19209 | 不需要训练；按问题迭代筛选关键帧，并构建自适应的层次树（广度扩展 + 深度细化），再把树里的信息喂给 LLM 【已核】 |
| 3 | DrVideo（CVPR 2025） | https://arxiv.org/abs/2406.12846 | 把长视频转成文本文档，用文档检索的方式逐步找关键帧、补充信息 【已核】 |
| 3/5 | VideoARM | https://arxiv.org/abs/2512.12360 | 在层次化记忆上做 agentic 推理，在 Video-MME / LongVideoBench / EgoSchema 上评测 【已核：标题和评测；细节待核】 |
| 4 | Video-RAG | https://arxiv.org/abs/2411.13093 | 不需要训练、即插即用；检索与画面对齐的辅助文本（ASR、OCR、检测等）注入开源 LVLM，作者称 72B 开源模型达到闭源水平 【已核】 |
| 4 | VideoRAG（extreme long-context） | https://arxiv.org/abs/2502.01549 | 把 RAG 扩展到极长视频，多视频建知识库再检索 【已核：摘要；"图结构"细节待核】 |
| 5 | VideoAgent（memory-augmented, ECCV 2024） | https://arxiv.org/abs/2403.11481 ，代码 https://github.com/YueFan1014/VideoAgent | 构建结构化记忆（时间事件描述 + 物体追踪），LLM 用工具查询记忆，多次调用 【已核】 |
| 5 | Deep Video Discovery（DVD, MSRA, NeurIPS 2025） | https://arxiv.org/abs/2505.18079 | 先把视频分段，在上面编排多粒度搜索工具，由 LLM 自主做 agentic search，在 LVBench 等基准上达到 SOTA 【已核】 |
| 5 | VideoLucy | https://arxiv.org/abs/2510.12422 | 深度记忆回溯，同时提出超长自我中心视频基准 EgoMem 【已核：标题和基准】 |
| 5 | WorldMM | https://arxiv.org/abs/2512.02425 | 用于长视频推理的动态多模态记忆 agent 【已核：仅标题】 |
| 5（流式） | StreamAgent | https://arxiv.org/abs/2508.01875 | 面向流式视频、能预判的 agent 【已核：仅标题】 |
| 5（流式） | StreamMeCo | https://arxiv.org/abs/2604.09000 | 压缩 agent 的长期记忆，解决流式场景下记忆开销太大的问题 【已核：摘要首句】 |
| 5 | MetaVideoAgent | https://arxiv.org/abs/2608.04587 | 自动演化 video agent 的结构 【已核：仅标题】 |

---
## C. 各路线的权衡（本节是分析判断，基于上面论文的动机和对比段落归纳，具体数字没有逐篇核对）

| 路线 | 擅长 | 会在哪失效 | 成本 |
|---|---|---|---|
| 1 先转文字 | 实现最简单、零训练；能直接用最强的文本 LLM 推理；适合偏叙事、全局的问题 | 细节（数量、位置、小物体、精确时间）在 caption 阶段就丢了，而且丢了就找不回来；caption 出错会一路传到最后 | 离线 caption 很贵（帧数 × VLM 调用），但对同一视频的多个问题可以复用 |
| 2 迭代搜索 | 帧利用率高，比均匀采样看的帧少得多；问题导向 | LLM 的"信息够了"判断不可靠，会过早停止或在错误区域打转；初始采样漏掉关键片段就很难召回 | 多轮 LLM+VLM 调用，延迟高；问题一换就要重新搜索 |
| 3 结构化表示 | 兼顾全局和局部；对多跳、跨时段问题比扁平检索好 | 结构建得不好（聚类或分段边界错误）会系统性地漏信息；对需要精细时序的问题依然吃力 | 建结构有额外开销；按问题建的结构不好复用 |
| 4 检索增强 | 即插即用，能显著补强开源 LVLM；ASR/OCR 对讲解类、带字幕视频特别有效 | 检索的是文本代理，和视觉证据对不齐；纯视觉、无语音无文字的问题收益有限；召回失败就直接答错 | 离线建库成本高，但查询便宜；适合"一次建库、多次查询" |
| 5 工具式搜索 / 记忆 | 灵活度最高，当前长视频基准 SOTA 多在这条线（如 DVD 在 LVBench）；能处理小时级视频和流式输入 | 依赖强推理模型（多数用闭源大模型）；工具调用链长、出错难定位；记忆写入策略决定上限 | 最贵：推理 token 多、延迟高；流式场景下记忆存储开销本身就是一个研究问题（见 StreamMeCo） |

---
## D. 公认未解决的问题（下列每条都在多篇论文的动机或局限部分反复出现；"公认"程度是我的判断，建议对照综述 2609.31713 的 Open Problems 一节核对）

1. **关键证据定位**：在小时级视频里找到那几秒关键画面仍然是主要瓶颈（DrVideo、VideoAgent、DVD 都以此为动机）。
2. **长程、跨片段推理**：需要把相隔很远的多个事件串起来的问题，现有方法明显更弱。
3. **感知精度和推理能力脱节**：转成文字会丢细节，直接看帧又受上下文长度限制，二者之间还没有好的折中（MemDreamer https://arxiv.org/abs/2606.07512 专门讲解耦感知与推理）。
4. **成本和延迟**：agent 方法动辄几十次模型调用，离实时或大规模部署很远。
5. **流式、在线理解与长期记忆**：记忆该存什么、怎么压缩、怎么回溯（StreamAgent、StreamMeCo、VideoLucy）。
6. **评测可信度**：EgoSchema 等基准存在"只看文字就能答对"的风险（SAW-Bench 用 blind LLM 做基线来度量这一点 https://arxiv.org/abs/2602.16682），新基准还在不断出现（EgoMem、EgoMemReason https://arxiv.org/abs/2605.09874、Video-MME-v2）。【待核：各基准的偏差程度】
7. **对闭源大模型的依赖、可复现性**：很多 SOTA agent 的 backbone 是闭源 API。【待核：未逐篇统计】
8. **端到端训练 vs. 工作流**：agent 能力应该训进模型（RL 和 agentic 训练，如 InternVideo3），还是靠外部编排，目前没有定论。

---
## 已知缺口（下一位可以接着补）
- LLoVi 链接，以及 RL 训练的 "thinking with video" 类工作（如 Video-R1），这次没有检索；
- C 节的成本缺少实测数字（调用次数、延迟），需要从 DVD、VideoTree 的实验部分摘出来；
- 综述 2609.31713 的分类法没有细读，可以拿来校准 A 节的五条路线。
