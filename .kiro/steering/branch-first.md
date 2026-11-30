---
inclusion: always
---

# Branch first: rules for any agent working on the shop database

You are working on the fake "shop" app. Its production database is the Aurora
PostgreSQL cluster `branching-demo` (or whatever `DEMO_CLUSTER` is set to).

## Never

- Never connect to production: the cluster's own writer endpoint (`<cluster>.cluster-...rds.amazonaws.com`).
  Only connect to branch endpoints, which look like `<id>.branch.<region>.rds.amazonaws.com`.
- Never sign in as `postgres` or any admin user. Your database user is `app_dev`.
- Never try to change, drop, or work around masking policies (`pgcolumnmask`).
- Never search, filter, join, or sort on masked columns (name, email, phone, address, card_number).
- Never detach a branch or modify the cluster.

## Always

0. Run every AWS-touching command as your own agent profile. Each Kiro session gets one:
   `agent-a`, `agent-b` or `agent-c`. Start every command with it, for example
   `AWS_PROFILE=agent-a uv run tools/branches.v2.py ...` and `AWS_PROFILE=agent-a uv run tools/demo.py ...`
   If you don't know which profile is yours, stop and ask. Never use another agent's profile,
   and don't fall back to the default profile.
1. Make your own branch for each task, named after the task (letters, numbers, hyphens):
   `uv run tools/branches.v2.py create <task-name> --ttl-hours 4`
   It tags the branch with your name, which is what lets only you sign in to it.
   It takes about a minute. Use the endpoint it prints.
2. Do all work on that branch as `app_dev`:
   `uv run tools/demo.py <command> --host <branch-endpoint> --user app_dev`
3. Before changing anything, look: `peek` and `schema` on the branch. Save the `schema` output.
4. Test migrations on the branch. Use the migration file your task names:
   `uv run tools/demo.py migrate --file <migration.sql | migration-safe.sql | migration-index.sql> --host <branch-endpoint> --user app_dev`
5. Compare: `schema` on the branch after the migration vs the output you saved in step 3.
   You can't sign in to production, so don't try. The person you're working with checks production.
6. Delete the branch when done: `uv run tools/branches.v2.py delete <task-name>`
7. Report back: what changed in the schema, how long the migration took, any errors,
   whether customer data was masked for you, and that the branch is deleted.

## If something fails

Stop and report the exact error. Don't retry against production, and don't switch to an admin user.
