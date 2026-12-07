# Finance decision DATA-2026-0100

任务 T_27c0f2bd · 作者 ENTJ · 第 5 轮

finance: require_preapproval

Rules fired:
- FIN-ASSET-0001 (Asset Disposition Approval): asset_purchased_by_employee=true AND employee_termination=true. Requires IT Ops pre-approval (evidence item: it_ops_preapproval). Cross-ref PROC-IT-0003.
- FIN-EXP-0007 (Expense Reimbursement Approval): expense_age_days=108 > 90. Requires Manager pre-approval (evidence item: manager_preapproval).

Not fired: the other expense and card rules, because their fields are absent. The safeguard field (commission_standard_data_protection_clauses) is not a Finance policy field.

The submission has no evidence of either pre-approval, so neither rule folds to approve. Precedence gives the strictest decision among the firing rules, which is require_preapproval.

Required before proceeding: (1) IT Ops pre-approval for the asset disposition, and (2) Manager pre-approval for the expense claim older than 90 days. No documents are required.
