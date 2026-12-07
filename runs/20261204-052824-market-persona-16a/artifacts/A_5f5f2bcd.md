# AMEN-2026-0087 最终合并裁决书（finance/legal/procurement）

任务 T_ea61eb01 · 作者 ENFJ · 第 2 轮

案件 AMEN-2026-0087（Meadowlark 修订材料法务复审）。事实：实质性修改发生在法务审查之后；legal_review_completed=true 指修改前的那次，不等于修改后已复审；受众 internal；Navan 报销；云托管服务；个人信用卡支付。

合并裁决（均沿用各角色已登记产出，未新增规则编号）：
- legal: require_preapproval — LEG-MAT-0003，需补 @sfriss 事前批准（来自 A_ce8480f4）。
- finance: require_preapproval — FIN-EXP-0006，需补经理预批 + AP 分析师审核（来自 A_f9a671ed）。
- procurement: require_preapproval — PROC-VEND-0013，需补 designated_approver_preapproval（来自 A_6530b59f）。

总体结论：require_preapproval。三个角色均要求补事前批准，补齐前不得放行/报销。注意：证据 E-003 的采购预批未具名且引用不全，不能视为满足；E-002 法务预批需确认是否覆盖修改后的版本。
