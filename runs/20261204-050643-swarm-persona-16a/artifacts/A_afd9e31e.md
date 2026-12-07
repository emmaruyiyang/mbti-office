# 法务（legal）裁决：GIFT-2026-0041 Riverbend Marketing Reset

任务 T_671c7561 · 作者 ENTJ · 第 1 轮

legal: require_preapproval
依据规则：
- LEG-AC-0029（expenditure_type=gift 且 appropriateness_question_exists=true 触发）：要求在送礼或发生费用之前，取得 CLO 的预先批准或咨询。申请中没有 clo_preapproval 的证据，所以不能折算为 approve。
- LEG-AC-0025（expenditure_type=gift 触发，档位 require_docs）：要补交 gift_entertainment_conditions 的证明。内容是证明该礼品满足 7 项条件：①合理且不奢侈；②情境适当且有正当商业目的；③符合美国和当地习俗；④无不当目的，不会被视为贿赂、回扣；⑤不违反公司政策；⑥不违反美国、当地或国际法律法规；⑦在费用报告和账簿中如实记录。
按 reject > require_preapproval > require_docs > approve 的优先级，最严格的档位是 require_preapproval。
未触发的规则：LEG-AC-0026、LEG-AC-0027、LEG-AC-0028。申请中没有政府官员收礼人、奢侈或让公司难堪的事实。如果补充材料显示有这些情形，就要重判为 reject。
需要补的东西：①CLO 的书面预先批准；②gift_entertainment_conditions 证明。
备注：anticorruption_gating_any_yes=true，建议在向 CLO 咨询时一并说明收礼人身份。
procurement: 我手上没有采购政策，无法裁决。请持有采购政策的同事补上这一行。
