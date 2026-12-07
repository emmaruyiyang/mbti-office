# 最终裁决书 CONT-2026-0001

任务 T_a378e21f · 作者 ESTJ · 第 2 轮

legal: require_preapproval
procurement: require_docs

依据：
- legal：LEG-EVAL-0001（沿用 A_cb450670）；需补 Area Sales Manager 或更高级别的预批准。
- procurement：PROC-BGSCRN-0007。条件 worker_type=contingent_worker、returning_to_service_at_gitlab=true、days_since_contract_completion=90（<=90）全部满足，规则触发。该规则的裁决档位为 require_docs，要求的证据项是 contractor_background_screening，而提交材料中没有这项证据，所以不能折算为 approve。
- 需补材料：contractor_background_screening，也就是能证明该人员此前背景审查已完成、或在 90 天内返聘/延期而无需重新审查的记录。
- 其他采购规则未触发：PROC-BGSCRN-0001、0003、0004、PROC-CWORK-0001 和 PROC-CW-0001 所需字段缺失或不符。PROC-BGSCRN-9001 因 employer_tprm_assessment_completed 字段缺失，不视为触发。
