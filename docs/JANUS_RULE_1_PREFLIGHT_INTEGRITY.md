# JANUS Rule 1 — Discover, verify, then change

Status: PROPOSED · READ-ONLY PREFLIGHT · NO LEARNING AUTHORITY

Before **any** repair, training change, new mechanism, migration or recovery:

1. **Pin identity:** capture repository, canonical default-branch SHA, component path, parent state SHA and relevant artifact digests.
2. **Search existing work:** inspect current implementation, its callers and tests, Git history (including deleted/renamed paths), previous fixes, active PRs and Meta Registry. Do not reintroduce an obsolete component merely because its historical path is missing.
3. **Check integrity:** compare invariants, history, checkpoints, optimizer/RNG continuity, and actual read/consumption paths. Distinguish absence from corruption and from relocation.
4. **Choose smallest intervention:** reuse or repair an existing live mechanism. If evidence is insufficient, emit HOLD with specific missing evidence; never create a parallel replacement by default.
5. **Verify independently:** run targeted negative tests, crash/concurrency/restart tests and protected GitHub Actions CI on the exact proposed SHA. Record failure cases and provenance.
6. **Promote only with authority:** preserve branch protection, independent review, SURVIVE and sealed MAAT; no candidate promotion, training admission, or write to canonical main from a preflight result.

Every preflight must publish a machine-readable receipt with: target SHA, searched paths and historical commits, current consumer, detected existing fix, evidence links, invariant verdicts, selected action, and unresolved blockers. The receipt is **observation**, not proof of a repaired or learned capability.

## Genesis historical warning

The merged historical mutation-memory scaffold is absent at its old path on current main. Historical commit `54652cad778feb25e6327a080415be5cacb68e2b` already addressed concurrent atomic-replace writers. Do not cherry-pick the 1323-commit-old tree. Identify current consumers and history first. Atomic replace is not physical append-only; do not claim otherwise.

## Required fail-closed outcomes

- `EXISTING_FIX_FOUND`: assess reuse, do not duplicate.
- `CURRENT_CONSUMER_NOT_FOUND`: investigation only, no code migration.
- `HISTORY_OR_CHECKPOINT_CORRUPT`: quarantine and block training.
- `INSUFFICIENT_EVIDENCE`: HOLD.
- `INTEGRITY_VERIFIED`: permits a narrowly scoped change proposal, **not** training or merge.

This rule is an engineering safeguard, not a medical mechanism or a claim about Parkinson's disease.
