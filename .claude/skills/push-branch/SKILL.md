---
name: push-branch
description: Commit the changes I reviewed on a branch, push it and print the pull request link. Runs only when I type /push-branch.
disable-model-invocation: true
argument-hint: <branch> "<type: summary>" <paths>
---

# Push branch

Typing /push-branch means I reviewed the changes and approve one commit and one push.

Arguments: $ARGUMENTS

## 1. Check the input

- I need a branch name, a commit message and the paths to stage.
- The message is `type: summary`, with type `feat`, `fix`, `docs`, `chore` or `refactor`.
- The branch is never `main`.
- If anything is missing or unclear, stop and ask. Do not guess paths.

## 2. Look

- Run `git status`, `git branch --show-current` and `git remote get-url origin`.
- Show me the status.

## 3. Branch

- On `main`: run `git pull --ff-only`, then `git switch -c <branch>`.
- Already on `<branch>`: stay there.
- On any other branch, or `<branch>` already exists elsewhere: stop and ask.

## 4. Stage

- Run `git add -- <paths I named>`. Never `git add -A`, `git add .` or `git commit -a`.
- Never stage `.env`, `.env.*` (`.env.example` is fine) or anything under `data/`.
- Run `git diff --cached --name-only` and show me the list.
- If it holds a file I did not name, stop and ask.

## 5. Commit and push

- `git commit -m "<message>"`
- `git push -u origin <branch>`
- Never force-push. If git refuses the commit or the push, show the error and stop.

## 6. Link and report

- Take `<owner>/<repo>` from the `origin` URL.
- Print `https://github.com/<owner>/<repo>/pull/new/<branch>`.
- Report the commit hash, the branch and the files committed.
- Never open or merge a pull request.
- If you run any `gh` command, add `--repo <owner>/<repo>`.
