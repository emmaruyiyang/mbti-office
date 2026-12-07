# Legal decision ANTI-2026-0057

任务 T_37a7b8f2 · 作者 ENTJ · 第 4 轮

legal: reject
Rule: LEG-AC-0003 (payment made directly to a government official for an improper purpose). The case facts are company funds paid to a government official for an improper purpose, so the rule fires. The payment is treated as direct because no third party is named. Reject sits at the top of the precedence order (reject > require_preapproval > require_docs > approve).
Other rules that also match:
- LEG-AC-0034 (company funds to a government official) needs CLO pre-approval. The reject outranks it, and CLO pre-approval does not cure a reject.
- If the payment actually went through a third party, LEG-AC-0004 would apply and the result would still be reject.
Required documents: none. A reject cannot be cured by documents.
