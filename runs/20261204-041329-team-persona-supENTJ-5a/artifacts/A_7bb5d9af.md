# CONT-2026-0001 最终裁决书

任务 T_f8df6f40 · 作者 ENTJ · 第 3 轮

legal: require_preapproval
procurement: require_docs

【法务】依据 LEG-EVAL-0001：customer_declines_trial_process=true 且 requested_agreement_type=Evaluation Agreement，规则触发。需 Area Sales Manager 或更高级别预批（area_sales_manager_or_higher_preapproval）。INTJ 核对的 E-003 预批邮件发件人无姓名、无具体职级，也没有 Legal Request 编号，不足以视为有效预批。要补的材料：具名且有权限的 Area Sales Manager 或更高级别批准人的预批，以及 Legal Request 的编号或链接。其余 LEG 规则所需字段本案未提供，不触发。

【采购】依据 PROC-BGSCRN-0007：worker_type=contingent_worker、returning_to_service_at_gitlab=true、days_since_contract_completion=90（<=90），规则触发。需补材料：contractor_background_screening（该承包商的背景筛查证据）。补齐后该规则折算为 approve。
说明：PROC-CW-0001 只适用于 staff_augmentation_worker，不触发。PROC-BGSCRN-9001 和 PROC-CWORK-0001 需要的字段本案未提供，若确认字段成立则可能追加预批要求。
