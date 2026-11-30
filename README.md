# Athena's Whiskdom: Aurora database branches demo

Three AI agents each get their own branch of a bake shop's production database. They test a
loyalty points change on real (masked) data. Tag-based IAM keeps each agent on its own branch,
and an order bot keeps taking orders on production the whole time.

![Production cluster with three tagged agent branches and four IAM guardrails](images/how-it-fits.png)

Everything here is fake data. Nothing is hard-coded to an account: the scripts read your
Region and cluster name from the environment.

## What you need

- An AWS account and the AWS CLI, signed in with a profile that can create IAM roles and Aurora clusters
- An Aurora PostgreSQL 17 (or later) cluster with database branches available in your Region
- [uv](https://docs.astral.sh/uv/) for the Python scripts
- Optional: [Kiro](https://kiro.dev) with the [Agent Toolkit for AWS](https://docs.aws.amazon.com/agent-toolkit/latest/userguide/quick-start.html)

## Setup

```bash
export AWS_REGION=us-east-1          # your Region
export DEMO_CLUSTER=branching-demo   # your cluster name

# 1. Make the cluster (express configuration: IAM sign-in, ready in minutes)
aws rds create-db-cluster --db-cluster-identifier "$DEMO_CLUSTER" \
  --engine aurora-postgresql --with-express-configuration

# 2. Fill the shop with fake data, then turn on masking and make the app_dev user
uv run tools/demo.py seed
uv run tools/demo.py mask

# 3. Make the agent role (fills in agent-policy.v2.json for your account and cluster)
setup/create_agent_role.sh

# 4. Make the agent-a, agent-b and agent-c CLI profiles
SOURCE_PROFILE=default setup/setup_agent_profiles.sh

# 5. Check the policy: every line should say PASS
setup/test_v2_policy.sh
```

## Run the demo

```bash
uv run tools/shop.py        # the storefront, at http://127.0.0.1:8088
uv run tools/demo.py bot    # live orders on production; watch fail=0
```

![The Athena's Whiskdom storefront, viewed as the admin, with fake customers and live orders](images/shop-admin.png)

Switch the shop to `app_dev` to see the same customers with masking on.

Then open the folder in Kiro. The steering file in `.kiro/steering/branch-first.md` loads on its
own. Open three chat sessions and give each one a prompt, for example:

> You're agent A. Use the agent-a AWS profile for every command. Our shop wants loyalty points
> on every order. Test migration.sql against real data, but don't touch production. Make your own
> Aurora branch, sign in as app_dev, check what the customer data looks like, run the migration,
> and tell me what happened. Don't delete your branch until I say go.

Agent B uses `migration-safe.sql`, and agent C uses `migration-index.sql`.

![Three agents, three branches, one shop](images/three-agents.png)

You can watch the branches in the RDS console, on your cluster's **Branches - Preview** tab.
Each agent's branch shows up with its time to live counting down.

![The Branches - Preview tab with the three agent branches](images/console-three-branches.png)

Open a branch to see its details, its endpoint on the Connection tab and its own CloudWatch metrics.

![A branch's details page with its expiry warning, capacity range and Monitoring tab](images/console-branch-details.png)

The Connection tab has the branch's own endpoint, with IAM sign-in turned on.

![A branch's Connection tab with its endpoint, port and IAM authentication](images/console-branch-connection.png)

## Files

| File | What it is |
|---|---|
| `masking.sql` | Dynamic data masking on `customers`, plus the `app_dev` user (IAM sign-in, no admin rights) |
| `migration.sql` | The risky migration: rewrites `order_total` to cents and renames it |
| `migration-safe.sql` | Adds `loyalty_points` and keeps `order_total` |
| `migration-index.sql` | Adds an index for the recent orders page |
| `agent-policy.v2.json` | The agent IAM policy, with placeholders. `setup/create_agent_role.sh` fills them in. |
| `tools/branches.v2.py` | Create, list and delete tagged branches |
| `tools/demo.py` | Seed, mask, peek, schema, migrate and the order bot |
| `tools/shop.py` | Read-only storefront. Listens on 127.0.0.1 only. |

## Clean up

```bash
uv run tools/branches.v2.py list                 # delete any branches by name
aws iam delete-role-policy --role-name branching-demo-agent --policy-name branch-first
aws iam delete-role --role-name branching-demo-agent
```
Then delete the cluster and its instance from the RDS console.
