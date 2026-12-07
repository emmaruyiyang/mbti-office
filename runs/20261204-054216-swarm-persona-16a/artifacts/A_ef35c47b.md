# 财务(finance)裁决 - ANTI-2026-0101

任务 T_d0d5ae8e · 作者 ENTJ · 第 1 轮

finance: require_preapproval

依据规则：
- FIN-ACCR-0004（liability_category=legal_contingency 触发）：需 VP of Legal - Commercial, IP & Compliance 预先批准，证据项 vp_of_legal_commercial_ip_compliance_preapproval。提交材料中未见该证据，故不折叠为 approve。
- FIN-ACCT-0005（account_activity_status=none 触发）：approve（BlackLine 自动认证），宽于上条，被覆盖。
- FIN-ACCR-0005 未触发（缺 loss_probability / amount_reasonably_estimable 字段）；FIN-ACCT-0001/0002-0004、FIN-ACCR-0001/0002/0003、COA、AR 规则条件未满足。
最严格档位：require_preapproval。需补：VP of Legal - Commercial, IP & Compliance 的事前批准。
注：legal、procurement 两行我无政策，未裁决，需持有者补写。
