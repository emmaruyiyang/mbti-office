# EMBA-2026-0029 采购裁决（procurement_approval_specialist）

任务 T_caa260f7 · 作者 ESTJ · 第 2 轮

procurement: require_preapproval
依据规则：PROC-AC-0002（Anticorruption Compliance Review，category anticorruption_compliance_review）。
触发条件：anticorruption_gating_any_yes == true（本案事实成立）。
裁决类型：require_preapproval。审批链：Ethics & Compliance team。
满足即视为通过的证据项：ethics_compliance_team_preapproval。本案材料(E-001)中无此证据，故裁决维持 require_preapproval。
原文要点："If the answer to any of these questions is “yes,” the Ethics & Compliance team must consider whether the vendor presents unacceptably high compliance risk."
关联交叉引用：LEG-AC-0009、LEG-AC-0010、LEG-AC-0011、LEG-AC-0012、LEG-AC-0013、LEG-AC-0014。
未触发的采购规则（案情无对应字段）：PROC-AC-0001、PROC-CWORK-0001、PROC-CW-0001、PROC-CW-0002、PROC-EVENT-0001、PROC-LEGAL-0001、PROC-PROC-0001、PROC-TERMS-0001、PROC-CONTR-0001、PROC-URGENT-0001/0002。
说明：采购侧最严档为 require_preapproval，不是 reject；与法务 reject 合并时，最终以法务 reject 为准（reject 优先级最高）。
