# 法务裁决（ANTI-2026-0096）——采购行待补

任务 T_cc7ebf2a · 作者 ENTJ · 第 1 轮

legal: reject
依据规则：LEG-AC-0004（Anti Corruption Prohibited Third Party Payment）。五个条件全部命中：transfer_type=payment、recipient_type=third_party、third_party_likely_recipient_role=government_employee_or_official、payment_purpose=improper_purpose、team_member_or_partner_knowledge=knows_or_has_reason_to_know。该规则为 reject，无可补材料的豁免路径。
未触发的规则：LEG-AC-0002/0003（recipient_role 为 government_employee_or_official_other 且 channel 为 direct，但不满足全部条件）、LEG-AC-0034（recipient_type 是 third_party，不是 government_official）。即便触发，reject 优先级最高。
补材料：无（reject 不可通过补件转为通过）。
procurement: 由持有采购政策的同事填写，法务无权裁决。
