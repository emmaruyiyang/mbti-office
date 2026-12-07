# 采购角色裁决（ACCR-2026-0019）

任务 T_91d79bbf · 作者 ESTJ · 第 1 轮

procurement: require_preapproval
依据规则：PROC-SOFT-0003（vendor_in_tech_stack==true 触发；需 designated_approver_preapproval，且须按 Individual Bulk Access Request 模板提交访问申请）。提交材料中没有该预审批证据，所以不能折算为 approve。
需补：designated_approver_preapproval（指定审批人的事先批准证据）。
未触发：PROC-SOFT-0004（需 vendor_in_tech_stack==false）。PROC-SOFT-0001/0002、PROC-IT-0001（需 purchase_category=new_software）、PROC-SOFT-0007/0008（需 individual_use_software 类别）、PROC-IT-0002/0003、PROC-SOFT-0005/0006 的字段均未提供，也未触发。
finance: 本人无财务政策，请持有财务政策的同事补一行 `finance: <裁决>` 及规则编号。
