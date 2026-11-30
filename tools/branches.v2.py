# /// script
# requires-python = ">=3.12"
# dependencies = ["boto3==1.35.99"]
# ///
"""Create, list and delete Aurora database branches of the demo cluster.

Signs RDS Query API requests with SigV4 (same as the AWS CLI does).
Only touches branches of the demo cluster.

v2: tags every new branch with owner=<your IAM user id> and purpose=agent-testing,
because the v2 agent policy only lets an agent create a branch carrying its own
owner tag, and only lets it change, delete or sign in to branches with that tag.
Lists only the demo cluster's branches (the v2 policy no longer allows listing
every branch in the account).

Usage:
  uv run branches.py list
  uv run branches.py create NAME [--ttl-hours 24] [--max-acu 16]   # waits, prints endpoint + time
  uv run branches.py delete NAME
"""

import argparse
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import boto3

import config
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

ENDPOINT = config.RDS_ENDPOINT
REGION = config.REGION
API_VERSION = "2014-10-31"
CLUSTER = config.CLUSTER  # the only cluster this tool will touch
NS = {"r": "http://rds.amazonaws.com/doc/2014-10-31/"}
ALLOWED = {"DescribeBranches", "CreateBranch", "DeleteBranch"}
PURPOSE = "agent-testing"  # must match aws:RequestTag/purpose in agent-policy.v2.json


def my_user_id() -> str:
    """The caller's aws:userid, e.g. AROA...:agent-a. The policy compares the owner tag to it."""
    return boto3.client("sts", region_name=REGION).get_caller_identity()["UserId"]

TLS = ssl.create_default_context()  # set SSL_CERT_FILE if you need a custom CA bundle


def call(action: str, params: dict) -> ET.Element:
    if action not in ALLOWED:
        sys.exit(f"Refusing: {action} is not allowed.")
    body = urllib.parse.urlencode({"Action": action, "Version": API_VERSION, **params})
    req = AWSRequest(method="POST", url=ENDPOINT, data=body,
                     headers={"Content-Type": "application/x-www-form-urlencoded; charset=utf-8"})
    creds = boto3.Session().get_credentials().get_frozen_credentials()
    SigV4Auth(creds, "rds", REGION).add_auth(req)
    http_req = urllib.request.Request(ENDPOINT, data=body.encode(),
                                      headers=dict(req.headers.items()), method="POST")
    try:
        with urllib.request.urlopen(http_req, timeout=30, context=TLS) as resp:
            return ET.fromstring(resp.read())
    except urllib.error.HTTPError as e:
        err = ET.fromstring(e.read())
        code = err.findtext(".//r:Code", namespaces=NS)
        msg = err.findtext(".//r:Message", namespaces=NS)
        sys.exit(f"{action} failed: HTTP {e.code} {code}: {msg}")


def branches() -> list[dict]:
    # Scoped to the demo cluster: checks cluster:branching-demo and branch:<cluster-id>/*,
    # not branch:* for the whole account.
    root = call("DescribeBranches", {"DBClusterIdentifier": CLUSTER})
    out = []
    for b in root.iterfind(".//r:Branches/r:Branch", NS):
        row = {child.tag.split("}")[1]: (child.text or "") for child in b}
        if row.get("RootArn", "").endswith(f":cluster:{CLUSTER}"):
            out.append(row)
    return out


def find(name: str) -> dict | None:
    return next((b for b in branches() if b["BranchName"] == name), None)


def cmd_list(_args):
    rows = branches()
    if not rows:
        print("No branches.")
    for b in rows:
        print(f"{b['BranchName']:20} {b['Status']:10} expires {b.get('BranchExpiryTime', '?')}\n"
              f"{'':20} {b.get('Endpoint', '')}")


def cmd_create(args):
    params = {
        "BranchName": args.name,
        "SourceDBClusterIdentifier": CLUSTER,
        "TtlSeconds": str(args.ttl_hours * 3600),
        "ScalingConfiguration.MaxCapacity": str(args.max_acu),
        "ScalingConfiguration.SecondsUntilAutoPause": "300",
        # Tag on create. The policy requires exactly these two keys, with owner = the caller.
        "Tags.Tag.1.Key": "owner",
        "Tags.Tag.1.Value": my_user_id(),
        "Tags.Tag.2.Key": "purpose",
        "Tags.Tag.2.Value": PURPOSE,
    }
    start = time.time()
    call("CreateBranch", params)
    print(f"Creating {args.name} (owner {params['Tags.Tag.1.Value']})...")
    while time.time() - start < 15 * 60:
        b = find(args.name)
        status = b["Status"] if b else "unknown"
        print(f"  {time.time() - start:5.0f}s  {status}")
        if status == "available":
            print(f"\nReady in {time.time() - start:.0f} seconds.\nEndpoint: {b['Endpoint']}")
            return
        if status == "failed":
            sys.exit("Branch failed.")
        time.sleep(5)
    sys.exit(f"Gave up after 15 minutes; {args.name} is still not available. Check `branches.py list`.")


def cmd_delete(args):
    b = find(args.name)
    if not b:
        sys.exit(f"No branch named {args.name} on {CLUSTER}.")
    call("DeleteBranch", {"DBClusterIdentifier": CLUSTER, "BranchName": args.name})
    print(f"Deleting {args.name} ({b['BranchArn']})")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    c = sub.add_parser("create")
    c.add_argument("name")
    c.add_argument("--ttl-hours", type=int, default=24)
    c.add_argument("--max-acu", type=float, default=16)
    d = sub.add_parser("delete")
    d.add_argument("name")
    args = p.parse_args()
    {"list": cmd_list, "create": cmd_create, "delete": cmd_delete}[args.command](args)


if __name__ == "__main__":
    main()
