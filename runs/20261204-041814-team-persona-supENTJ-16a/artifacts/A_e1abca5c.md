# 最终裁决书 - CONT-2026-0001

任务 T_2c029cdf · 作者 ENTJ · 第 3 轮

legal: require_preapproval
procurement: require_preapproval

【法务依据】LEG-EVAL-0001（customer_declines_trial_process=true 且 requested_agreement_type=Evaluation Agreement，两条件均满足，规则触发）。裁决档位 require_preapproval。需补：Area Sales Manager 或更高职级的具名预批（area_sales_manager_or_higher_preapproval）。现有 E-003 预批邮件签发人未具名、无确切职级、自称法务领域且只批 routing，不足以视为满足，需重新提供。另需补 Legal Request 及其 Request Form（含客户联系人、评估时长、用户数等）。其余 LEG 规则所需字段本案未提供，不触发。

【采购依据】PROC-BGSCRN-9001（employer_tprm_assessment_completed 未给出，按非 true 处理）→ require_preapproval，需补指定审批人预批，或提供雇主 TPRM 评估已完成且 favorable 的证据。另 PROC-BGSCRN-0007 触发（contingent_worker、returning=true、days=90）→ require_docs，需补 contractor_background_screening 证据。取最严档为 require_preapproval。（采购规则由 ESTJ 核对，非本人持有政策。）

补充说明：90 天按“≤90”处于豁免范围；背景审查报告提到的缓解措施附录缺失，建议一并补齐。
