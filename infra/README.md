# Deploying the AI layer (AWS CDK)

| Resource | Purpose |
|---|---|
| Lambda (Python 3.12, arm64) | Runs the agent team; 5 min timeout, reserved concurrency 10 |
| Lambda Function URL (IAM auth) | `POST /run` and `POST /feedback`, SigV4 signed |
| Amazon Bedrock Guardrail + version | Prompt-attack filter; blocks AWS keys and passwords; anonymises emails and IPs |
| S3 bucket (encrypted, versioned, private) | Team playbook (long-term memory) across invocations |
| IAM policy | Invoke only the two configured models, apply only this guardrail, read/write one S3 object |
| CloudWatch dashboard | Quality, iterations, user rating, tokens, cost, latency, retries, guardrail blocks |
| CloudWatch alarms + SNS | Quality below the eval gate, hourly cost spike, failed runs, Lambda errors |

## Deploy

Prerequisites: AWS CLI credentials, Node.js (for the CDK CLI), and model access to Claude Sonnet 4.6 and Claude Haiku 4.5 in Amazon Bedrock.

```bash
cd infra
pip install -r requirements.txt
npx aws-cdk bootstrap                # once per account/region
npx aws-cdk deploy -c alarmEmail=you@example.com
```

## Call it

```bash
python scripts/invoke.py <FunctionUrl> examples/cloud_inventory.json
python scripts/invoke.py <FunctionUrl> --feedback <run_id> 5 "accurate and actionable"
```

## Why these choices
See [`docs/decisions/`](../docs/decisions/), in particular ADR-005 (Lambda Function URL instead of API Gateway) and ADR-006 (two layers of guardrails).
