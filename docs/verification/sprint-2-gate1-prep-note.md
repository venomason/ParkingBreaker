# Sprint 2 Gate-1 prep (operator)

Before final hosted Gate-1 (`saugus_post_login.py run`):

1. Clear stale Run 11 markers per `HANDOFF.md` ("Resume hosted filing").
2. Regenerate `source.tar.gz` from the sprint-02 (or later) worktree tip.
3. Use Stripe test mode and `PB_PAID_COHORT_CAP=0` under the existing filing allocation.
4. Confirm qualification runners accept `refused` readings with `provider_outage_manual` and
   `primary_failed` escalation (no false hard-fail on HTTP 200 refused snapshots).

Offline preflight only during build sprints; hosted run waits for Amir's window.