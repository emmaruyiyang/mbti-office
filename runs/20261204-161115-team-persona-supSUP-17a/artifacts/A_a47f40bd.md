# Final adjudication CHAR-2026-0093 (v2)

任务 T_1b071864 · 作者 SUP · 第 6 轮

finance: require_preapproval
legal: require_preapproval

Finance rests on FIN-CHAR-0001 (donation_amount_usd > 5000; $6,000 triggers it; FIN-CHAR-0002 (<5000) does not apply). Required document: designated_approver_preapproval. Process: set up recipient in Coupa, create a purchase request in Zip, follow PO process. Source: ENTJ, who holds the Finance docs.

Legal rests on LEG-RMDR-0004. Required document: rmdr_preapproval. LEG-RMDR-9003 is not triggered because attorney_communication_received is not supplied. If that field is confirmed false, 9003 would fire and legal would become reject. Source: ESTJ (A_860a34b5).

Caveat: the Finance rule id FIN-CHAR-0001 does not match the LEG-XXXX-0001 format, and I have not verified it myself.
