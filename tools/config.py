"""Settings for the demo. Everything comes from your environment, nothing is hard-coded.

  AWS_REGION      Region of your cluster (default us-east-1)
  DEMO_CLUSTER    Name of your Aurora PostgreSQL cluster (default branching-demo)
  DEMO_HOST       Optional. Your cluster's writer endpoint. Looked up for you if unset.
  RDS_ENDPOINT_URL  Optional. Only if you need a non-default RDS API endpoint.
"""

import functools
import os

import boto3

REGION = os.environ.get("AWS_REGION") or os.environ.get("DEMO_REGION") or "us-east-1"
CLUSTER = os.environ.get("DEMO_CLUSTER", "branching-demo")
RDS_ENDPOINT = os.environ.get("RDS_ENDPOINT_URL") or f"https://rds.{REGION}.amazonaws.com/"
if not RDS_ENDPOINT.endswith("/"):
    RDS_ENDPOINT += "/"


def rds_client():
    return boto3.client("rds", region_name=REGION, endpoint_url=RDS_ENDPOINT)


@functools.cache
def prod_host() -> str:
    """Your cluster's writer endpoint (production)."""
    if os.environ.get("DEMO_HOST"):
        return os.environ["DEMO_HOST"]
    cluster = rds_client().describe_db_clusters(DBClusterIdentifier=CLUSTER)["DBClusters"][0]
    return cluster["Endpoint"]
