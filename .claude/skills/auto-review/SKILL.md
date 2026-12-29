---
name: auto-review
description: In-depth review of the current branch by a fresh sub-agent, followed by a back-and-forth between it and this session until every finding is resolved, with the developer deciding. Use when asked to auto-review, or as a step of work-issue. Costs a lot of tokens, so don't start it unprompted.
---

Three roles: the **reviewer** (a sub-agent that hasn't seen this conversation), **you** (the author's side), and the
**developer**, who has the final say.

## 1. Start the reviewer

Spawn one `general-purpose` agent, not a `fork`: a fork inherits this conversation, and with it the assumptions the
review is meant to test. Tell it what the change is *for* (issue link or one or two sentences) but not how you
approached it, what you're unsure of, or what you already checked.

Give it this brief, filled in:

> Review the current branch of <repo path>. Purpose: <purpose>.
>
> The change is everything from `git diff $(git merge-base origin/main HEAD)` plus untracked files
> (`git ls-files --others --exclude-standard`). Read CLAUDE.md first. You are read-only: no edits, commits, pushes or
> GitHub comments. Running tests and linters is fine.
>
> Read each changed file in full, not only the diff, then follow the change outward: callers, consumers of changed
> data, and other code that writes the same state. Look for, in this order: wrong behaviour, security and permission
> gaps, data loss, broken CLAUDE.md invariants, missing or weak tests, then needless complexity.
>
> Before reporting a finding, try to disprove it. Open the code that would have to be wrong and quote the lines. If a
> guard elsewhere already handles it, drop the finding. Never report something with "I didn't check whether...": check.
> Skip anything a linter or formatter enforces, and don't pad: no findings is a valid result.
>
> For each finding give: an ID (F1, F2...), severity (blocker / should fix / minor), `file:line`, the concrete input or
> state that goes wrong and what happens, and your evidence. End with what you checked and found sound, and what you
> couldn't verify.
>
> You will get replies. Concede when shown evidence and hold your position when not; don't agree just to finish.

Keep its agent ID, since every later round goes to this same agent through `SendMessage`.

## 2. Triage

Check each finding against the code yourself, then take one position:

- **Accept**: it's right. Say what the fix would be.
- **Dispute**: it's wrong. Needs evidence: a `file:line`, a passing test, a reproduction. "Unlikely" isn't evidence.
- **Ask**: it turns on intent, scope or product behaviour. Only the developer can answer.

Send disputes back to the reviewer before going to the developer. It either concedes or answers with new evidence. If
you two still disagree after two exchanges on a finding, stop and make it an **Ask** with both positions.

## 3. Developer checkpoint

Show a table of every finding, including those the reviewer conceded: ID, severity, one-line summary, position, proposed
action. Put the Asks first, each with your recommendation. **Change no code until the developer has answered.** They may
overrule either side.

## 4. Fix and re-review

Make the agreed fixes, run the relevant checks, then send the reviewer what changed and which findings were declined and
why. Ask it to verify each fix, and to review the fixes themselves for new problems. New findings go through steps 2
and 3 again.

Finish when the reviewer has nothing open that the developer hasn't settled. After three rounds, stop anyway and hand
over what's left: more rounds rarely help, and usually mean the disagreement is about design.

## 5. Report

What was fixed, what was declined and why, anything out of scope worth its own issue (don't file it unasked), and what
neither of you could verify. If the reviewer turned out to be wrong a lot, say so.
