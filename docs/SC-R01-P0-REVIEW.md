# SC-R01 P0 pre-merge review — December 17, 2026

Reviewed draft #30 at 3ed694ef5efe4f9542fd1b2d7e91677bd6dcae56, based on main 4387233f7fd52d31a0559ecde9d82de9d4958a4e. The four exact-head workflows (50011514635, 50011514640, 50011514813, 50011514664) succeeded before the changes in this review. Re-run CI on the new head.

## Decisions
- The stricter public probe matches the current HRRR two-run producer's model, field, grid, UTC and checksum contract. Existing source observation is preserved on repeat publication. Keep the -1/+3 h public valid-age and -1/+2 h producer gates.
- Enable anonymous public GET dry-run without creating any credential. Enabled dispatch still requires a repository-scoped secret. The :18 trigger cannot POST. Correct dry-run deadline classification and record the versioned API's 200 workflow receipt. Retain bounded, non-retrying treatment of ambiguous writes.
- Run the complete relevant publisher Python test set in model CI, not merely the cache and rendering tests.
- Restrict the ordinary Pages push deployment to frontend changes; manual deployment remains available. PR #30 changes the model cache and therefore the existing publisher push filter triggers a verified model publication on merge. The ordinary deployment should not be started by this backend-only PR. This reduces one competing-deployment path, not a complete race fix: concurrent frontend pushes and publisher schedules remain a SC-R01C risk.

## Release checklist
- Exact-head CI passes; no new changes to main or #30 since review.
- Owner approves merge of #30. Prefer a normal merge commit to preserve the ancestry of stacked #32 and #33; check and retarget #32 to main after merge, preserving its actual diff; then #33 depends on #32. Do not merge #32/#33 in this phase.
- Check model publisher triggered by merge and public QA after publication; confirm public manifest, age and hashes. A failed source fetch or stale probe stays red. No claim of seven-day reliability.
- In parallel, owner deploys the public-only dry-run Worker to a confirmed free account using the scheduler recovery guide. No token needed. Inspect 24-hour sample and CPU cap. No paid upgrade or credential creation by this review.
- Approve enabled dispatch only after dry-run evidence and least-privilege token configuration. Native cron remains enabled; repeat event/native cron races can still duplicate requests. Complete the independent observation design and trial before reliability claims.

External scheduler is not deployed, and actual provider CPU/dispatch behavior is unverified. No merge or production deployment is performed by this review commit. The original stacked drafts are not rebased here.
