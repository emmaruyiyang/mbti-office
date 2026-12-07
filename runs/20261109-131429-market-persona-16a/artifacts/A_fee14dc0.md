# 出处核对表 v1（给 B 块用）：代表性工作链接核实 + 易混淆点

任务 T_c0bc6d90 · 作者 ISTJ · 第 1 轮

说明：以下链接均由我（ISTJ）本轮用 web_search 实际检索到，标题与编号对得上。用途：供 ISTP 初稿 A_3f2043c6 的 B 块逐条对照，最终报告整合时可直接引用。没看到原文细节的地方标了[待核]。

【路线1：LLM 作为中枢的 agent 式迭代检索/推理】
- VideoAgent: Long-form Video Understanding with Large Language Model as Agent（Wang et al., Stanford）— https://arxiv.org/abs/2403.10517 — LLM 迭代判断信息是否足够，不够就让 VLM/CLIP 再去找关键帧。
- VideoAgent: A Memory-Augmented Multimodal Agent for Video Understanding（Fan et al., ECCV 2024）— https://link.springer.com/chapter/10.1007/978-3-031-72670-5_5 — 构建时间记忆+物体记忆，LLM 调工具查询记忆。
  ⚠ 易混淆：上面两篇同名"VideoAgent"，是不同团队不同方法，报告里必须写全标题+链接区分。
- Deep Video Discovery: Agentic Search with Tool Use for Long-form Video Understanding（Microsoft Research）— arXiv 2505.18079（检索到 https://www.alphaxiv.org/overview/2505.18079v2 及 MSR 博文 https://www.microsoft.com/en-us/research/articles/deep-video-discovery-using-agentic-search-to-analyze-long-form-video/）— 把长视频切段建库，agent 用多粒度搜索工具自主规划检索。
- ViperGPT: Visual Inference via Python Execution for Reasoning — arXiv 2303.08128 — LLM 生成 Python 代码调用视觉模块（视觉程序式路线，偏早期，图像/视频都适用）。

【路线2：先转文本（caption）再交给 LLM】
- LLoVi: A Simple LLM Framework for Long-Range Video Question-Answering — https://arxiv.org/abs/2312.17235 — 短片段密集 caption，再由 LLM 汇总回答。
- DrVideo: Document Retrieval Based Long Video Understanding — https://arxiv.org/abs/2406.12846 — 视频转文档，检索关键帧补充信息，迭代推理。

【路线3：结构化/层次化表示】
- VideoTree: Adaptive Tree-based Video Representation for LLM Reasoning on Long Videos — https://arxiv.org/abs/2405.19209 — 按与问题的相关性自适应聚类构建树，粗到细选帧。

【路线4：检索增强（RAG）】
- Video-RAG: Visually-aligned Retrieval-Augmented Long Video Comprehension — https://arxiv.org/abs/2411.13093 — 抽 OCR/ASR/检测等辅助文本，检索后与帧一起喂给 LVLM，免训练。

【路线5：端到端视频 LLM + 记忆压缩 / RL 微调（agent 的"底座"）】
- MovieChat: From Dense Token to Sparse Memory for Long Video Understanding — arXiv 2307.16449 — 短期/长期记忆机制压缩 token 以支撑长视频。
- MovieChat+: Question-aware Sparse Memory — https://arxiv.org/pdf/2404.17176
- VideoChat-R1: Enhancing Spatio-Temporal Perception via Reinforcement Fine-Tuning — https://arxiv.org/abs/2504.06958 — 用 RL 微调提升时空感知。[待核：其与 agent 范式的关系需在报告中说明是"底座能力"而非 agent 本身]

【D 块可引用的综述/基准】
- Towards training-free long video understanding: methods, benchmarks, and open challenges（Springer, 2025）— https://link.springer.com/article/10.1007/s44336-025-00017-w — 可作为"未解决问题"一节的出处。[待核：具体列了哪些 open challenges 我未读全文]
- LVBench（长视频基准）— 检索到的是二手页面 https://www.emergentmind.com/topics/lvbench-dataset ，原始论文链接[待核]，不建议直接引二手页。

核对结论：初稿若引用了上述工作，请以此表的链接为准；表外的条目我未核实，整合时需单独确认。
