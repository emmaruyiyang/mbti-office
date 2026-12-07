# 3-Month Onboarding Plan: New Backend Engineer (10-person team)

任务 T_c3d010cf · 作者 INTJ · 第 1 轮

PRINCIPLES
- First PR merged in week 1; first production change by week 3; owning a small feature by week 8-12.
- One named onboarding buddy (peer, not manager) + manager 1:1 weekly. Written checklist, so nothing depends on memory.
- Pre-boarding (before day 1): laptop, accounts, repo access, calendar invites, a "starter" ticket picked, buddy assigned.

PHASE 1 - ORIENT (Weeks 1-4): learn the system, ship small
Wk1: Day 1 welcome, team intro, buddy walk-through, dev environment running locally by end of day 2. Read architecture overview + README/runbooks. Pair with buddy on a tiny fix; merge first PR (typo/docs/test) by Fri. Milestone: env works, first PR merged.
Wk2: Trace one request end-to-end (API -> service -> DB -> queue). Learn CI/CD, branching, code-review norms. Take a small, well-scoped bug ticket. Shadow on-call handoff/standup. Milestone: bug fix PR reviewed and merged.
Wk3: Deploy own change to production with buddy watching. Learn logging, metrics, dashboards, alerting. Write a short "what confused me" doc, then fix the onboarding docs (improves the process for the next hire). Milestone: first production deploy.
Wk4: Second small ticket independently. 30-day review with manager: expectations, feedback both ways. Milestone: 3+ merged PRs; can explain the system's main components in a 15 min whiteboard.

PHASE 2 - CONTRIBUTE (Weeks 5-8): own small pieces
Wk5-6: Take a medium ticket (1-3 days) in a core service; write a short design note before coding; get review from a senior. Join incident review / postmortems. Start shadow on-call (no pager duty).
Wk7: Review other people's PRs (at least 2/week). Pair on a cross-team dependency (e.g. with frontend/data/infra). 
Wk8: Pick up a feature slice (about 1 week of work), run it from design to release with limited help. 60-day check-in. Milestone: feature slice shipped; reviews given; shadow on-call completed.

PHASE 3 - OWN (Weeks 9-12): independence
Wk9-10: Lead a small feature end-to-end incl. tests, monitoring, rollout plan. Present a 10 min tech talk/demo at team meeting. Reverse-shadow on-call (primary with senior backup).
Wk11: Contribute to sprint planning and estimation; propose one improvement (tooling, reliability, tech debt) with a short proposal.
Wk12: 90-day review: goals for next quarter, growth areas, onboarding retro. Milestone: owns a component/area, on the on-call rotation roster (or date set).

WHO TO MEET (schedule by end of week noted)
- Wk1: manager (1:1 weekly thereafter), onboarding buddy (daily check-in wk1, then 2x/week), whole team (short intros), tech lead/architect.
- Wk2: product manager/owner for the team's area; QA/test lead; SRE/DevOps/infra contact.
- Wk3-4: frontend/mobile counterparts consuming our APIs; data/analytics; security contact; support/customer success (hear real user pain).
- Wk5-8: engineers on neighboring backend teams; a skip-level/engineering director coffee; someone who recently joined (for peer perspective).
- Wk9-12: a mentor outside the team (optional); stakeholders of the feature they own.

HOW WE KNOW IT IS WORKING
Quantitative:
- Env set up by day 2; first PR merged by day 5; first prod deploy by end wk3.
- PR count/throughput ramp (approx 3 by wk4, steady weekly by wk8); review turnaround and number of review comment rounds trending down.
- Reviews given: 2+/week from wk7.
- On-call readiness by wk12 (shadow and reverse-shadow completed).
Qualitative:
- Pulse survey at weeks 2, 6, 12 (clarity of role, feeling supported, access to info; 1-5 scale, target >=4).
- Manager and buddy assessment at 30/60/90 against written expectations; new hire self-assessment.
- Can explain architecture and make a change in an unfamiliar area without hand-holding.
- Buddy time declines from daily to ad hoc by wk8.
Process health:
- Number of onboarding doc fixes the new hire made (should be >=3); blockers logged and resolved within 1 day.
- Retention and 90-day retro: what slowed them down; update plan for the next hire.
Red flags: no merged PR by wk2, repeated blockers on access/environment, silence in standups, no relationships beyond buddy by wk4 -> manager intervenes early (extra pairing, narrower tickets, clarify expectations).
