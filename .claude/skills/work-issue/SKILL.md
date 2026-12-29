---
name: work-issue
description: Take a GitHub issue from reading it to a branch that's ready for the developer to commit, using cross-test and auto-review along the way. Use when asked to work on, start or pick up an issue by number.
argument-hint: <issue number(s)>
---

This sets the order of work. It doesn't widen permissions: CLAUDE.md, the developer's personal rules (including
`CLAUDE_DEFER`) and the session's permission mode all still apply. Never commit, push, open a PR, or comment on or close
the issue; the developer does that.

## 1. Understand

Read the issue with its comments (`gh issue view <n> --comments`) and the code it touches. Issues here are often a
sentence or two, so the scope usually isn't settled by the text.

Then stop and give the developer: what you take the issue to mean, the approach you recommend, a rough size against the
300-400 addition target (with a split if it won't fit), and any questions whose answers would change the work. Wait for a
go-ahead. If the issue is unambiguous and small, say so in a line and carry on.

## 2. Branch

Follow CLAUDE.md's "Git workflow", naming the branch `<issue>-<short-slug>`. If the working tree isn't clean, ask what
to do with the changes; never stash or discard them on your own.

## 3. Build

If the issue changes an existing screen, capture the "before" now (see Captures). It's a nuisance to get back later.

Implement with tests. If the agreed approach turns out wrong, or the scope grows, go back to the developer instead of
improvising. Leave migrations to them, as CLAUDE.md says: describe the schema change needed and stop there.

## 4. Verify

1. Run the lint, format, typecheck, test and build commands for each half you touched, and the comment density script.
2. Run the `cross-test` skill if you added tests.
3. If it's visible in a browser, try it in the running app and capture the "after".
4. Bump the version if CI's `check-version-bump` will need it. Anything above a patch is the developer's call.

## 5. Review

Run the `auto-review` skill, including its developer checkpoint. For a trivial change (copy, config, a one-line fix),
offer to skip it. Repeat step 4 for whatever the review changed.

## 6. Hand over

Short: what changed and why, what was verified and how, what wasn't, decisions the developer should look at first,
addition count, and a suggested commit message. Send the before/after captures with it.
Placeholders left for them to write go in a list with `file:line`.

## Captures

Save to `.claude/captures/<issue>/` (gitignored) as `<screen>-before.png` and `<screen>-after.png`. Same user, data,
theme and viewport in both, or the comparison means nothing. Take 1280px wide, plus 320px if the layout changed. Use
video only for motion or a multi-step interaction. A brand-new screen only needs an "after".

Use a throwaway Playwright script in the scratchpad, borrowing the e2e package's install:

```js
import { createRequire } from "node:module";
const { firefox } = createRequire("<repo>/frontend/e2e/package.json")("@playwright/test");
const browser = await firefox.launch();
const context = await browser.newContext({ viewport: { width: 1280, height: 800 } }); // recordVideo: { dir } for video
```

If the browser is missing, run `pnpm exec playwright install firefox` from `frontend/e2e`.

Log in as a seeded dev user (`make db-seed`; credentials in CLAUDE.md), never a real account. `make user` sets a seeded
user's licence and arcana step. Note a seeded user's state before changing it and put it back after. For an ordinary
user that's usually `make user DEV_USER=<name> LICENCE=none STEP=0`; without `LICENCE` it grants a perpetual licence.

Look at every capture before sending it.
