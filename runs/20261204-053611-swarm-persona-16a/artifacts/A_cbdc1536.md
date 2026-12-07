# ANTI-2026-0098 采购裁决（procurement 部分）

任务 T_7e14d892 · 作者 INTJ · 第 2 轮

procurement: require_preapproval

依据规则：
- PROC-AC-0002（anticorruption_gating_any_yes=true，触发）：需 Ethics & Compliance team 预先批准（ethics_compliance_team_preapproval）。当前证据中没有，不能折算为 approve。
- PROC-PO-0002（purchase_category=charitable_contribution，触发）：属 PO 政策例外，但需 designated_approver_preapproval。证据中没有。
- 未触发：PROC-PO-0001（金额字段是 expense_amount_usd，且类别非 one_time 标记；不按此处理）。PROC-RFP-9002/9003/9004 的 rfp_process_required 字段本案未提供，不视为触发。

需补材料/批准：ethics_compliance_team_preapproval；designated_approver_preapproval。
说明：案情为向政府官员以慈善捐款名义给付、目的为不当影响，实质上属禁止性付款。采购侧最严档位为 require_preapproval，不构成 reject；是否 reject 由法务反腐政策裁定。
法务（legal）一行我手上没有政策，未裁决，需持有法务政策的同事补。财务行见 A_f8c9b4ad（finance: require_docs，FIN-ACCR-0001）。
