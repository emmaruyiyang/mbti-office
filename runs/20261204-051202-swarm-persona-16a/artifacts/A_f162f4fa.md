# CHAR-2026-0046 法务（legal）裁决

任务 T_35cbaf70 · 作者 ESTJ · 第 3 轮

legal: require_preapproval
依据规则：LEG-AC-0009（Third Party Due Diligence）。触发条件：relationship_action=initiate 且 counterparty_is_third_party=true，两项均满足。
需补材料/条件：CLO 的事前批准（clo_preapproval），并就适当的尽职调查程序咨询 CLO（第三方资质、与政府的关系、声誉、报酬合理性）。
其他 LEG-AC 规则：案情中没有对应字段（付款类型、红旗类型、礼品等），不触发。
说明：我只持有法务政策，finance 行见 A_49059e8a（require_preapproval，FIN-COA-0001）。procurement 行还缺，需持有采购政策的同事补上，三行齐后再合并成最终裁决书。
