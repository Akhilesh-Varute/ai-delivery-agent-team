<#
  Publishes this folder as a new GitHub repository under your own account.
  Commits are authored by you only (no co-authors).

  Usage (PowerShell, inside this folder):
    .\publish.ps1                                   # uses the active gh account
    .\publish.ps1 -GitHubUser <your-github-login>   # switch gh account first
    .\publish.ps1 -Private                          # create a private repo
#>
param(
  [string]$RepoName = "ai-delivery-agent-team",
  [string]$GitHubUser = "",
  [string]$AuthorName = "Akhilesh Varute",
  [string]$AuthorEmail = "",
  [switch]$Private
)
$ErrorActionPreference = "Stop"

foreach ($cmd in "git", "gh") {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "$cmd is not installed or not on PATH." }
}

if ($GitHubUser) {
  Write-Host "Switching gh to account '$GitHubUser'..."
  gh auth switch --hostname github.com --user $GitHubUser
}
gh auth status --hostname github.com | Out-Null
if ($LASTEXITCODE -ne 0) { throw "gh is not signed in. Run: gh auth login" }

$login = gh api user --jq .login
$ghId  = gh api user --jq .id
if (-not $AuthorEmail) { $AuthorEmail = "$ghId+$login@users.noreply.github.com" }
Write-Host "Publishing as GitHub user: $login  |  commit author: $AuthorName <$AuthorEmail>"

if (Test-Path .git) { throw ".git already exists here. Remove it or publish manually." }

git init -b main | Out-Null
git config user.name  "$AuthorName"
git config user.email "$AuthorEmail"
git add -A
git commit -m "AI delivery story and multi-agent Bedrock POC" | Out-Null

$visibility = if ($Private) { "--private" } else { "--public" }
gh repo create $RepoName $visibility --source . --remote origin --push `
  --description "End-to-end AI delivery: provider-agnostic multi-agent GenAI with evals, guardrails, model comparison, IaC and a team that learns. Reference deployment on Amazon Bedrock (Claude Sonnet 4.6)."

gh repo edit "$login/$RepoName" --add-topic ai-engineering,generative-ai,llm,ai-agents,multi-agent,llmops,llm-evaluation,amazon-bedrock,aws-cdk,python | Out-Null

Write-Host ""
Write-Host "Done: https://github.com/$login/$RepoName"
git log --format="Commit %h by %an <%ae>" -1
