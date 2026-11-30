#!/usr/bin/env bash
# Creates the IAM role the three agents use, with agent-policy.v2.json filled in for YOUR
# account, Region and cluster. Writes the filled-in copy to setup/agent-policy.local.json.
#
# Who can become the agent: only IAM principals in your own account that are also allowed
# sts:AssumeRole on this role. Tighten TRUSTED_PRINCIPAL to your own role ARN if you like.
#
# Usage: setup/create_agent_role.sh
# Undo:  aws iam delete-role-policy --role-name branching-demo-agent --policy-name branch-first
#        aws iam delete-role --role-name branching-demo-agent
set -euo pipefail
cd "$(dirname "$0")/.."

REGION="${AWS_REGION:-us-east-1}"
CLUSTER="${DEMO_CLUSTER:-branching-demo}"
ROLE_NAME="${AGENT_ROLE_NAME:-branching-demo-agent}"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
TRUSTED_PRINCIPAL="${TRUSTED_PRINCIPAL:-arn:aws:iam::${ACCOUNT_ID}:root}"
RESOURCE_ID=$(aws rds describe-db-clusters --region "$REGION" --db-cluster-identifier "$CLUSTER" \
  --query 'DBClusters[0].DbClusterResourceId' --output text)

sed -e "s/REGION/${REGION}/g" -e "s/ACCOUNT_ID/${ACCOUNT_ID}/g" \
    -e "s/CLUSTER_RESOURCE_ID/${RESOURCE_ID}/g" -e "s/CLUSTER_NAME/${CLUSTER}/g" \
    agent-policy.v2.json > setup/agent-policy.local.json

cat > setup/agent-trust.local.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "AWS": "${TRUSTED_PRINCIPAL}" },
    "Action": "sts:AssumeRole"
  }]
}
EOF

if aws iam get-role --role-name "$ROLE_NAME" >/dev/null 2>&1; then
  echo "Role $ROLE_NAME already exists, updating its policy."
else
  aws iam create-role --role-name "$ROLE_NAME" \
    --assume-role-policy-document file://setup/agent-trust.local.json >/dev/null
  echo "Created role $ROLE_NAME."
fi
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name branch-first \
  --policy-document file://setup/agent-policy.local.json
echo "Policy branch-first is on $ROLE_NAME (cluster $CLUSTER in $REGION)."
