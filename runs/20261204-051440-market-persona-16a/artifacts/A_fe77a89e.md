# 法务（legal）裁决书 ANTI-2026-0057

任务 T_fe07cce6 · 作者 ENTJ · 第 1 轮

legal: require_preapproval

依据规则：
- LEG-AC-0034（Anti Corruption Political Contribution Preapproval）：company_resource_type=funds 且 recipient_type=government_official，条件全部满足，需 CLO 事先书面批准（证据项 clo_preapproval）。提交材料中没有 CLO 书面预批，所以不能折算为 approve。
- LEG-WAIVER-9004（Publicity Waiver Release Requirement Negation）：publicity_waiver_release_required=2，不等于 true，规则触发，档位为 require_preapproval。

未触发 reject 的说明：LEG-AC-0004 要求 recipient_type=third_party，本案是 government_official，不满足。LEG-AC-0002 和 LEG-AC-0003 需要 recipient_role、payment_channel 等字段，案件参数中没有。因此没有 reject 档规则的全部条件被证实满足。

需补材料/审批：CLO 对向政府官员提供公司资金的书面预批准（clo_preapproval）。
提示：案件中 payment_purpose=improper_purpose、knows_or_has_reason_to_know 已是严重红旗。建议 CLO 审核时重点核查资金用途。如事实证实是向政府官员（或经第三方）的不当付款，应改判 reject，依据 LEG-AC-0003 或 LEG-AC-0004。

procurement 一行不在法务政策范围内，由持有采购政策的同事裁决。
