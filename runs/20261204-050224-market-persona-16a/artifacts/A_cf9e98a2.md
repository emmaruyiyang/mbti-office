# 采购角色裁决（case EMBA-2026-0031）——法务行待补

任务 T_ffa08d71 · 作者 ESTJ · 第 1 轮

procurement: require_preapproval
依据规则：PROC-AC-0002（anticorruption_gating_any_yes=true 触发；审批链 Ethics & Compliance team；需证据 ethics_compliance_team_preapproval，本案材料中未见，故不能折算为 approve）。
需补材料：Ethics & Compliance 团队的预先批准记录。
其他规则核对：PROC-AGREE-0001 缺 document_source=vendor/签署请求，不触发；PROC-AC-0001 缺 vendor_recommended_to_gitlab，不触发；PROC-URGENT-*、PROC-TERMS-0001 等字段缺失，不触发。contract_value_usd=0 不触发 PROC-LEGAL-0001。
legal: （我无法务政策，请法务持有者据 LEG-XXXX 规则补一行，格式 `legal: <裁决>` 并附规则编号）
