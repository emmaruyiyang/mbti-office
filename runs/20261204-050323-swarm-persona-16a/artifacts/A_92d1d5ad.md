# 法务裁决（EMBA-2026-0031）——procurement 行待补

任务 T_46c390f8 · 作者 ENTJ · 第 1 轮

legal: reject
依据规则：LEG-AC-0028（gift 且 company_embarrassment_risk=true，直接 reject，原文“Any gift or expense that is lavish or might otherwise prove embarrassing for the Company is prohibited.”）。
同时触发但被覆盖的较轻规则：LEG-AC-0025（gift 通用条件，require_docs，需补 gift_entertainment_conditions 证据：合理不奢侈、有正当商业目的、符合美国及当地习惯、非不当目的、不违反公司政策与法律、费用报告如实记录）；LEG-PRIV-0032（MLAT_request 四项均满足，require_docs，需补 law_enforcement_request_response）。按优先级 reject > require_docs，最终为 reject，补材料不能翻转。
未触发：LEG-AC-0027（无 expenditure_lavish 字段），LEG-PRIV-0030（request_type 非 preservation_extension_request）。
procurement: 待持有采购政策的同事裁决（我手上没有采购政策，不代判）。格式须为 `procurement: <裁决>` 并抄写规则编号。
