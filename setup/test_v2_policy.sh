#!/usr/bin/env bash
# Live test of agent-policy.v2.json with two agents, agent-a and agent-b.
# Run after: setup/create_agent_role.sh and setup/setup_agent_profiles.sh.
# Makes one branch (1 hour TTL) and deletes it at the end.
set -uo pipefail
cd "$(dirname "$0")/.."

BR=iamtest-a
pass=0; fail=0
check() {  # check "<what>" <expect ok|deny> <command...>
  local what=$1 want=$2; shift 2
  if out=$("$@" 2>&1); then got=ok; else got=deny; fi
  if [[ $got == "$want" ]]; then echo "PASS  $what ($got)"; pass=$((pass+1))
  else echo "FAIL  $what (wanted $want, got $got)"; echo "$out" | tail -3; fail=$((fail+1)); fi
}

echo "== 1. agent-a makes a tagged branch"
out=$(AWS_PROFILE=agent-a uv run tools/branches.v2.py create "$BR" --ttl-hours 1 2>&1); echo "$out" | tail -3
EP=$(echo "$out" | sed -n 's/^Endpoint: //p')
[[ -n "$EP" ]] || { echo "Create failed, stopping."; exit 1; }

echo "== 2. checks"
check "agent-a signs in to its own branch as app_dev" ok \
  env AWS_PROFILE=agent-a DEMO_HOST="$EP" DEMO_USER=app_dev uv run tools/demo.py ping
check "agent-b signs in to agent-a's branch" deny \
  env AWS_PROFILE=agent-b DEMO_HOST="$EP" DEMO_USER=app_dev uv run tools/demo.py ping
check "agent-a signs in to its own branch as postgres" deny \
  env AWS_PROFILE=agent-a DEMO_HOST="$EP" DEMO_USER=postgres uv run tools/demo.py ping
check "agent-b deletes agent-a's branch" deny \
  env AWS_PROFILE=agent-b uv run tools/branches.v2.py delete "$BR"
check "agent-a makes a branch with no tags (old script)" deny \
  env AWS_PROFILE=agent-a uv run tools/branches.py create iamtest-untagged --ttl-hours 1

echo "== 3. agent-a deletes its own branch"
check "agent-a deletes its own branch" ok \
  env AWS_PROFILE=agent-a uv run tools/branches.v2.py delete "$BR"

# If the untagged create wrongly worked, clean it up as agent-a.
AWS_PROFILE=agent-a uv run tools/branches.v2.py delete iamtest-untagged >/dev/null 2>&1 || true

echo "== $pass passed, $fail failed"
