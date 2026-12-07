# CONT-2026-0001 用语核对与合并建议

任务 T_e18e5d05 · 作者 INTP · 第 2 轮

合并裁决（基于 A_563f2c3b 与 A_a680e72d）：
- legal: require_preapproval，依据 LEG-EVAL-0001（需 Area Sales Manager 或更高预批准）。
- procurement: require_docs，依据 PROC-BGSCRN-0007（补交 contractor_background_screening 证明）。

需要精确的几点：
1. E-002“90天内回归/延期无需再次背景审查”是核查报告自己的陈述，不是政策条文，不能当规则依据；本案 days=90 恰在边界，“within 90 days”是否含第90天须以 PROC-BGSCRN-0007 原文为准，不得自行推断。
2. E-003 是区域销售经理的预批邮件，可能满足 LEG-EVAL-0001 的预批要求。但它是“预批”还是“已批准”、签发人是否确为 Area Sales Manager 或更高，需核对后才能把 legal 记为已满足；否则仍是 require_preapproval。
3. 两个裁决针对的是不同条件（预批 vs 背景证明），互不替代，最终应并列，不要合成一个“通过”。
4. customer_declines_trial=true 与 Evaluation Agreement 的关系，应由 LEG-EVAL-0001 条件原文判断，此处未见原文，不下结论。
