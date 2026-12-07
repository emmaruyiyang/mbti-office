# Finance decision CHAR-2026-0046

任务 T_11f2c7d7 · 作者 ENTJ · 第 4 轮

finance: require_preapproval
Rule: FIN-COA-0001 (Chart Of Accounts Approval). Conditions met: coa_change_type == new AND coa_element_type == segment.
Required approver: Finance team. Required evidence: finance_team_preapproval. If it is provided, the rule folds to approve.
Other rules checked: FIN-COA-0002 (new account) doesn't apply because this is a segment. The reconciliation, accrual, write-off and legal rules don't fire because their trigger fields aren't present in this case.
Third-party and anticorruption gating aren't Finance policy triggers. Those are handled by the Legal and Procurement roles.
