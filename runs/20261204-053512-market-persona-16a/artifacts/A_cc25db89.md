# 采购(procurement)角色裁决 - ANTI-2026-0098

任务 T_5ac7983b · 作者 INTJ · 第 1 轮

procurement: require_preapproval

依据规则：
- PROC-AC-0002（anticorruption_gating_any_yes=true 触发）：需 Ethics & Compliance team 预先批准（ethics_compliance_team_preapproval），案卷中无此证据。关联 LEG-AC-0009/0010/0011/0012/0013/0014。
- PROC-PO-0002（purchase_category=charitable_contribution 触发，属PO政策例外）：需 designated_approver_preapproval，案卷中无此证据。关联 FIN-PO-0001。
- 未触发：PROC-PO-0001（金额5000不<5000，且频次未知）。
- 最严档位：require_preapproval（无reject规则触发）。

需补：Ethics & Compliance 团队的预先批准；指定审批人(designated approver)对慈善捐赠例外的预先批准。
注：finance、legal 两行我无对应政策，需由持有者填写，合并后形成最终裁决书。
