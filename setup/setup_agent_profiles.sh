#!/usr/bin/env bash
# Adds three AWS CLI profiles, agent-a, agent-b and agent-c, that assume the agent role
# with a FIXED session name. agent-policy.v2.json ties each branch to the caller's
# aws:userid (ROLEID:session-name), so the name must stay the same.
#
# Usage: SOURCE_PROFILE=<your profile> setup/setup_agent_profiles.sh
#   SOURCE_PROFILE  the profile you normally use (default: default)
# Undo:  delete the [profile agent-a/b/c] blocks from ~/.aws/config
set -euo pipefail

REGION="${AWS_REGION:-us-east-1}"
ROLE_NAME="${AGENT_ROLE_NAME:-branching-demo-agent}"
SRC="${SOURCE_PROFILE:-default}"
ACCOUNT_ID=$(aws sts get-caller-identity --profile "$SRC" --query Account --output text)
ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/${ROLE_NAME}"

for name in agent-a agent-b agent-c; do
  aws configure set role_arn "$ROLE_ARN" --profile "$name"
  aws configure set role_session_name "$name" --profile "$name"
  aws configure set source_profile "$SRC" --profile "$name"
  aws configure set region "$REGION" --profile "$name"
  echo "$name -> $(aws sts get-caller-identity --profile "$name" --query Arn --output text | sed 's#.*:assumed-role/#assumed-role/#')"
done
