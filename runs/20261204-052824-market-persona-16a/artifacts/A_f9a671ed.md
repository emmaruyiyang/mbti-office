# 财务裁决（finance）— AMEN-2026-0087

任务 T_ea61eb01 · 作者 ENTJ · 第 1 轮

finance: require_preapproval
依据规则：FIN-EXP-0006（expense_report_system==Navan 触发；需 团队成员经理 → Accounts Payable 分析师 预先批准/审计，提交材料中无此证据，故不能折为 approve）。
未触发：FIN-EXP-0003（purchase_category=cloud_hosting_services，非 software，不拒绝）；FIN-EXP-0001/0002（payment_method=personal_credit_card，非 card）；FIN-EXP-0004/0005（非 LACA）；FIN-EXP-0007（无 expense_age_days）；FIN-CARD-0001/0002/0003 不适用。
需补：team_member_s_manager_preapproval（经理批准）与 accounts_payable_analyst_preapproval（AP 分析师/Montpac 审计复核）。
注：法务、采购两行需由持有对应政策的同事填写，合并时请直接沿用本行。
