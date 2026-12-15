"""Call the deployed Function URL with SigV4 (IAM auth) using your AWS credentials.

    python scripts/invoke.py <function-url> examples/cloud_inventory.json
    python scripts/invoke.py <function-url> --feedback <run_id> 5 "useful"
"""

import json
import sys
import urllib.request

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest


def signed_post(url: str, payload: dict) -> dict:
    session = boto3.Session()
    region = url.split(".lambda-url.")[1].split(".")[0]
    request = AWSRequest(method="POST", url=url, data=json.dumps(payload),
                         headers={"content-type": "application/json"})
    SigV4Auth(session.get_credentials(), "lambda", region).add_auth(request)
    req = urllib.request.Request(url, data=request.body, headers=dict(request.headers), method="POST")
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read())


if __name__ == "__main__":
    base = sys.argv[1].rstrip("/")
    if sys.argv[2] == "--feedback":
        print(signed_post(f"{base}/feedback", {"run_id": sys.argv[3], "rating": int(sys.argv[4]),
                                               "comment": sys.argv[5] if len(sys.argv) > 5 else ""}))
    else:
        records = json.load(open(sys.argv[2], encoding="utf-8"))
        print(json.dumps(signed_post(f"{base}/run", {"records": records}), indent=2))
