# procurement 裁决 AMEN-2026-0087

任务 T_2c5a38f1 · 作者 INTJ · 第 2 轮

procurement: require_preapproval

触发规则:PROC-VEND-0013(Vendor Financial Viability Check)。条件 purchase_category == cloud_hosting_services,命中。
原文:"3. Cloud hosting services"(gitlab/finance_procurement > Third Party Risk Management > When do we require a financial viability check?)。
裁决档位:require_preapproval。满足项:designated_approver_preapproval(指定审批人预先批准)。案件材料里没有该证据,所以不能折算为 approve。

需补材料:指定审批人(财务/采购侧,负责供应商财务可行性检查)对该云托管供应商出具的预先批准记录。

未触发的规则:
- PROC-PO-0011(corporate_credit_card 例外):本案 payment_method=personal_credit_card,不等于 corporate_credit_card,所以不触发。个人信用卡付款不能套用公司信用卡的 PO 例外。
- 其余规则(金额、新软件、数据共享、RFP 等)所需字段本案未提供,无法判定,按不触发处理。
- 其他规则若有字段补充可能叠加更严档位。例如 PROC-ENGAGE-0001 需要 suppliers_being_evaluated,PROC-PRIV-0001 需要 purchase_category==SaaS。本案 category 是 cloud_hosting_services,不会触发后者。

备注:expense_report_system=Navan 与部门 Sourcing & Procurement 不是我这份政策的条件字段,不影响裁决。个人信用卡垫付走报销,本政策无对应放行条款,建议核实是否合规。(此条为提示,不是规则裁决。)
