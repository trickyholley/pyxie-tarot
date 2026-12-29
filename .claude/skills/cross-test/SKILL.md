---
name: cross-test
description: Check that a branch's new tests fail against the old code, which shows they exercise the change rather than pass regardless. Use after adding backend or frontend unit tests, before calling a branch done, or when asked to cross-test.
---

Run from the repo root:

```
python3 .claude/skills/cross-test/cross_test.py [base-ref]
```

`base-ref` defaults to `origin/main`; run `git fetch` first if it may be stale. Uncommitted work is included, and the
working tree is never touched (the old source goes in a temporary worktree). E2E specs aren't covered.

Backend tests use the one local dev DB for both versions, so on a branch with a migration, old code runs against the
new schema. Read a schema error there as noise, not as proof.

## Reading the result

- **OK - fails on old code**: read the bracketed reason. An assertion about the new behaviour is good evidence. A 404,
  a missing prop or an `AttributeError` only shows the feature didn't exist, so say so.
- **OK, WEAK**: the file couldn't be imported on old code. Same caveat.
- **CHECK - passes on old code**: decide which of these it is, by reading the test:
  - *Regression guard*: deliberately protects behaviour that already existed. Fine. Confirm it can fail by breaking the
    code it guards, running it, and restoring that code exactly (copy the file aside first; don't `git checkout` it,
    which would drop uncommitted work).
  - *Weak test*: meant to cover the change but doesn't. Fix it.
- **CHECK - skipped**: usually no Postgres or `backend/.env`. Nothing was proven.
- **CHECK - no new tests**: only existing tests changed. Go by the INFO list.
- **INFO - existing tests that still pass on old code**: covers every existing test in the changed files, since the script
  can't tell which ones were edited. Check the diff: a test edited to match new behaviour shouldn't be listed here.
- **BROKEN**: failing or skipped on this branch. Deal with it before anything else.

Exit code 1 means something needs a look, not necessarily that something is wrong.

## Report

One line per new test that isn't a clean "fails on old code", with your verdict. Don't list the clean ones, just count
them. Never weaken or delete a test to make this pass.
