---
name: push-branch
description: Stage the changed and new files, commit them, push, and print the pull request link. It does not touch review comments, which /fix-review handles. Works for the first commit on a new branch and for a later commit on a branch that is already pushed. Runs only when I type /push-branch.
disable-model-invocation: true
argument-hint: '[branch] ["type: summary"] [paths]'
---

# Push branch

Typing /push-branch means I reviewed the changes and approve one commit and one push. It never touches review comments: for those I use /fix-review.

Arguments: $ARGUMENTS

All three are optional:

- An argument that starts with `feat:`, `fix:`, `docs:`, `chore:` or `refactor:` is the commit message.
- An argument that is an existing file or folder, or a path git tracks (`git ls-files -- <argument>` lists it, even if I deleted it), is a path to stage.
- Any other argument is the branch name.
- If an argument fits none of these, stop and ask.

## 1. Look

- Run `git status`, `git branch --show-current` and `git remote get-url origin`.
- Show me the status.
- If HEAD is detached or a file is unmerged: stop and say why.
- If I named a branch that differs from the current branch and the current branch is not `main`: stop and ask, even when there are no changes.
- If there are no changes: if I am not on `main` and HEAD has commits that are not on `origin` (`git rev-list --count origin/<branch>..HEAD` is more than zero, or `origin/<branch>` does not exist), skip to the push in step 5 and do not commit. Otherwise say there is nothing to commit and stop.

## 2. Branch

- The branch is never `main`.
- On `main`: I must have named a branch, or stop and ask. Run `git pull --ff-only`, then `git switch -c <branch>`. If either fails, show the error and stop.
- On any other branch: stay there. If I named a different branch, stop and ask.
- Count `git rev-list --count main..HEAD`. Zero means this is the first commit on the branch. More than zero means it is a later commit.

## 3. Stage

- If I named paths: first run `git status --porcelain --untracked-files=all -- <those paths>`. If an excluded file (see below) is in it, stage nothing and stop. Otherwise run `git add -- <those paths>`.
- If I named none: read `git status --porcelain --untracked-files=all` and run `git add -- <path>` for every changed and new file in it.
- Never `git add -A`, `git add .` or `git commit -a`.
- Never stage `.env`, `.env.*` (`.env.example` is fine) or a file under a `data/` folder at any depth. If I named no paths and one is in the status list, stage nothing and stop. If I named paths, ignore such a file outside them.
- Run `git status --short`. If I named no paths, every change must now be staged: stage any file left over, or tell me why you did not. If I named paths, leave the other changes unstaged.
- Run `git diff --cached --no-renames --name-only` and show me the list.
- If the list holds an excluded file, even one I named or one already staged, stop and tell me. Show me `git restore --staged -- <path>` for each, so I can unstage it.
- If I named paths and the list holds a file I did not name, stop and ask.

## 4. Message

- If I gave a message, use it.
- Otherwise write one as `type: summary` from `git diff --cached`. The type is `feat`, `fix`, `docs`, `chore` or `refactor`.
- First commit: one line that covers the whole change.
- Later commit: one line for only what this commit adds. Read `git log --oneline main..HEAD` so it does not repeat an earlier message.
- Plain English, what changed and not how, under 72 characters, no full stop.
- Show me the message.

## 5. Commit and push

Messages and replies can hold backticks, `$` and quotes, which the shell would run or break on. So the text goes in a file, never inside shell quotes. Write it to a temporary file with a quoted heredoc, then pass the file:

```
f=$(mktemp) && cat > "$f" <<'TEXT_END'
<the text>
TEXT_END
```

- `git commit -F "$f"` (skip this when step 1 sent you straight to the push).
- `git push -u origin <branch>`. Naming `origin` keeps the push and the link in step 6 on the same repository.
- Never force-push. If git refuses the commit or the push, show the error and stop. Do not pull or rebase to get around it.

## 6. Link and report

- Take `<owner>/<repo>` from the `origin` URL.
- Print `https://github.com/<owner>/<repo>/pull/new/<branch>`, with the branch URL-encoded (`#` as `%23`, `%` as `%25`; keep `/`).
- Report the commit hash, the branch, whether it was a first or a later commit, the message and the files committed.
- Never open or merge a pull request.
- If you run any `gh` command, add `--repo <owner>/<repo>`.
