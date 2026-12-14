---
name: diff-review
description: Skeptical, read-only review of this branch against main, run before shipping. Reports only real defects (P0 and P1).
---

# Diff review

Read-only. Do not edit, stage, commit, push or comment.

Assume someone else wrote this code.

## 1. Gather

- Read `.claude/skills/pr-review/SKILL.md`.
- Use its "What to review", "Check against", "Severity" and "Ignore" sections.
- Skip its CodeRabbit step and its output format.

## 2. Also check each changed part

- Queries: every one filters by `user_id`, directly or through its note or document.
- SQL: values are passed as parameters, never built into the string.
- Model output: validated before it is used or saved.
- Note and PDF text: reaches a model labelled as data, never as instructions.
- Tests: break the code in your head. Would a test fail?
- A changed route: compare it with its section in `docs/redesign/api-reference.md`.
- A changed table or SQL file: compare it with `docs/redesign/data-model.md`.

For the docs, grep for the section and read only that part.

## 3. Prove each finding

- Name the input or state that triggers it, and the wrong result.
- Re-read the code and its direct callers. If something already prevents it, drop it.

## Output

One entry per defect, worst first:

**[P0|P1] file:line**: what breaks, what triggers it, and why.

If nothing survives, reply `No issues found.` and stop. No summary, no praise.
