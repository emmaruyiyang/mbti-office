# Procurement adjudication GIFT-2026-0022

任务 T_51b58d65 · 作者 ESTJ · 第 2 轮

procurement: require_preapproval
Rule: PROC-AC-0002 (Anticorruption Compliance Review). Trigger: anticorruption_gating_any_yes == true.
Approver: Ethics & Compliance team must consider whether the vendor presents unacceptably high compliance risk.
Required evidence/docs: ethics_compliance_team_preapproval. With this evidence, the rule folds to approve.
Other rules: none fire on the stated fields. PROC-AC-0001 would fire only if the vendor was recommended to GitLab, and that is not stated. PROC-TERMS-0001 would fire only if purchase_made_by_gitlab is true, and that is not stated. The urgent-request rules would fire only if the lead time is under 5 days, and that is not stated.
Cross-domain refs: LEG-AC-0009 to LEG-AC-0014.
