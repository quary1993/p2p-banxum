#!/usr/bin/env bash
# Print a qualifying PR run ID, or exit nonzero so main runs the tests itself.
set -euo pipefail

[[ "$GITHUB_EVENT_NAME" == push && "$GITHUB_REF" == refs/heads/main ]]
[[ "$REUSE_UNTIL" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]
[[ "$(date -u -d "$REUSE_UNTIL" +%F)" == "$REUSE_UNTIL" ]]
today=$(date -u +%F)
latest=$(date -u -d '+7 days' +%F)
[[ ! "$REUSE_UNTIL" < "$today" && ! "$REUSE_UNTIL" > "$latest" ]]

identity=$(git show -s --format='%P %T' "$GITHUB_SHA")
read -r base head tree extra <<< "$identity"
[[ "$base" =~ ^[0-9a-f]{40}$ && "$head" =~ ^[0-9a-f]{40}$ && "$tree" =~ ^[0-9a-f]{40}$ && -z "$extra" ]]
# Always recheck changes to the test rules, dependency locks and deployment tools.
git diff --quiet "$base" "$GITHUB_SHA" -- .github .dockerignore Makefile pyproject.toml uv.lock \
  frontend/package.json frontend/package-lock.json infra backend/Dockerfile.deploy frontend/Dockerfile.deploy

# Read only GitHub's job metadata. Do not fetch artifacts or execute code from a PR.
api="repos/$GITHUB_REPOSITORY/actions"
runs=$(gh api --method GET "$api/workflows/ci.yml/runs" -f event=pull_request \
  -f status=success -f head_sha="$head" -F per_page=20)
ids=$(jq -r --arg repo "$GITHUB_REPOSITORY" --arg head "$head" '
  [.workflow_runs[] | select(.event == "pull_request" and .conclusion == "success"
    and .head_repository.full_name == $repo and .head_sha == $head
    and (.run_started_at | fromdateiso8601) >= (now - 21600)) | .id][:3][]' <<< "$runs")
for id in $ids; do
  jobs=$(gh api "$api/runs/$id/jobs?filter=latest&per_page=100")
  if jq -e --arg marker "Full PR tests passed for $identity" '
    any(.jobs[]; .name == "checks" and .conclusion == "success"
      and any(.steps[]; .name == "Agent handoff checks" and .conclusion == "success")
      and any(.steps[]; .name == $marker and .conclusion == "success"))' <<< "$jobs" >/dev/null; then
    printf '%s\n' "$id"
    exit 0
  fi
done
exit 1
