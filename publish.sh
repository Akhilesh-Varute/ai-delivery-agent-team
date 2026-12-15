#!/usr/bin/env bash
# Publishes this folder as a new GitHub repository under your own account.
# Commits are authored by you only (no co-authors).
#   ./publish.sh                         # uses the active gh account
#   GITHUB_USER=<login> ./publish.sh     # switch gh account first
#   PRIVATE=1 ./publish.sh               # private repo
set -euo pipefail
REPO_NAME="${REPO_NAME:-ai-delivery-agent-team}"
AUTHOR_NAME="${AUTHOR_NAME:-Akhilesh Varute}"

command -v git >/dev/null || { echo "git not installed"; exit 1; }
command -v gh  >/dev/null || { echo "gh not installed"; exit 1; }
[ -n "${GITHUB_USER:-}" ] && gh auth switch --hostname github.com --user "$GITHUB_USER"
gh auth status --hostname github.com >/dev/null || { echo "Run: gh auth login"; exit 1; }

LOGIN=$(gh api user --jq .login)
GH_ID=$(gh api user --jq .id)
AUTHOR_EMAIL="${AUTHOR_EMAIL:-$GH_ID+$LOGIN@users.noreply.github.com}"
echo "Publishing as $LOGIN | author: $AUTHOR_NAME <$AUTHOR_EMAIL>"

[ -d .git ] && { echo ".git already exists here"; exit 1; }
git init -b main >/dev/null
git config user.name  "$AUTHOR_NAME"
git config user.email "$AUTHOR_EMAIL"
git add -A
git commit -m "AI delivery story and multi-agent Bedrock POC" >/dev/null

VIS="--public"; [ "${PRIVATE:-0}" = "1" ] && VIS="--private"
gh repo create "$REPO_NAME" $VIS --source . --remote origin --push \
  --description "End-to-end AI delivery: provider-agnostic multi-agent GenAI with evals, guardrails, model comparison, IaC and a team that learns. Reference deployment on Amazon Bedrock (Claude Sonnet 4.6)."
gh repo edit "$LOGIN/$REPO_NAME" --add-topic ai-engineering,generative-ai,llm,ai-agents,multi-agent,llmops,llm-evaluation,amazon-bedrock,aws-cdk,python >/dev/null
echo "Done: https://github.com/$LOGIN/$REPO_NAME"
git log --format="Commit %h by %an <%ae>" -1
