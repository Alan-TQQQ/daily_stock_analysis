#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 2 || $# -gt 3 ]]; then
  echo 'Usage: bash dispatch-stock-report.sh probe|production OWNER/REPO [DEFAULT_BRANCH]' >&2
  exit 2
fi

mode=$1
repository=$2
ref=${3:-main}
if [[ ! "$repository" =~ ^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$ ]] ||
   ! git check-ref-format "refs/heads/$ref"; then
  echo 'Use a valid GitHub OWNER/REPO and default branch.' >&2
  exit 2
fi

case "$mode" in
  probe)
    inputs=(-f 'inputs[mode]=schedule-probe')
    ;;
  production)
    read -r today weekday hour < <(TZ=Asia/Taipei date '+%F %u %H')
    if (( weekday > 5 || 10#$hour < 19 )); then
      echo 'Skipped: outside the weekday 19:00–23:59 window in Asia/Taipei.'
      exit 0
    fi
    inputs=(-f 'inputs[mode]=full' -f "inputs[cloud_schedule_date]=$today")
    ;;
  *)
    echo 'Mode must be probe or production.' >&2
    exit 2
    ;;
esac

# Claude Code's GitHub proxy supplies the credential for the attached repository.
gh api --hostname github.com --method POST \
  -H 'Accept: application/vnd.github+json' \
  -H 'X-GitHub-Api-Version: 2026-03-10' \
  "repos/$repository/actions/workflows/00-daily-analysis.yml/dispatches" \
  -f "ref=$ref" "${inputs[@]}"
