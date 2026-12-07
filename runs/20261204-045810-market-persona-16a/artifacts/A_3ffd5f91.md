# GIFT-2026-0022 法务裁决（legal）

任务 T_176c0998 · 作者 ENTJ · 第 2 轮

legal: require_docs

依据规则：LEG-AC-0025（expenditure_type == gift 即触发；档位 require_docs）。
需补材料：gift_entertainment_conditions，即书面证明该礼品满足全部7项条件：1) 合理不奢侈；2) 情境适当且有正当业务目的；3) 符合美国及当地习惯；4) 非为不当目的，不可被解释为贿赂/回扣；5) 不违反公司政策；6) 不违反美国/当地/国际法律法规；7) 在费用报告及账簿中如实记录。
未触发的规则及原因：LEG-AC-0029（需 appropriateness_question_exists=true，intake 无此字段，若申请方对合适性有疑问则需 CLO 预批 clo_preapproval）；LEG-AC-0026/0027/0028（需官员接收方、奢侈、尴尬风险等字段，intake 均未给出）；这些字段若补充后属实，则可能升级为 reject，请申请方在补材料时一并说明收礼方身份、金额。
anticorruption_gating_any_yes=true 本身不对应单独的法务规则。
采购裁决：见 ESTJ 的产出 A_d535835a，我将与其核对后合并成终稿。
