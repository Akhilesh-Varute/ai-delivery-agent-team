"""Reference deployment of the AI layer on AWS (the provider here is Amazon Bedrock).

  Lambda Function URL (IAM auth) -> Lambda (agent team) -> Amazon Bedrock (Converse)
                                         |-> Bedrock Guardrail (managed safety)
                                         |-> S3 (team playbook = long-term memory)
                                         '-> CloudWatch (EMF metrics, dashboard, alarms)

Least privilege throughout: the function may only invoke the two configured
models, apply its own guardrail, and read/write one S3 object.
"""

from __future__ import annotations

from pathlib import Path

from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    Stack,
    aws_bedrock as bedrock,
    aws_cloudwatch as cw,
    aws_cloudwatch_actions as cw_actions,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_logs as logs,
    aws_s3 as s3,
    aws_sns as sns,
    aws_sns_subscriptions as subs,
)
from constructs import Construct

REPO_ROOT = Path(__file__).resolve().parent.parent
NAMESPACE = "AIAgentTeam"


def _model_arns(stack: Stack, profile_id: str) -> list[str]:
    """A global inference profile routes to any commercial region, so the
    function needs the profile ARN plus the foundation model in every region."""
    base_model = profile_id.split(".", 1)[1] if profile_id.split(".", 1)[0] in {"global", "us", "eu", "apac", "jp", "au"} else profile_id
    return [
        f"arn:aws:bedrock:{stack.region}:{stack.account}:inference-profile/{profile_id}",
        f"arn:aws:bedrock:*::foundation-model/{base_model}",
    ]


class AgentTeamStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        ctx = self.node.try_get_context
        primary = ctx("primaryModelId") or "global.anthropic.claude-sonnet-4-6"
        fast = ctx("fastModelId") or "global.anthropic.claude-haiku-4-5-20251001-v1:0"

        # ---- Memory: team playbook ------------------------------------------
        bucket = s3.Bucket(
            self, "PlaybookBucket",
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            versioned=True,  # every lesson change is recoverable
            removal_policy=RemovalPolicy.RETAIN,
        )

        # ---- Managed safety: Amazon Bedrock Guardrail -----------------------
        guardrail = bedrock.CfnGuardrail(
            self, "Guardrail",
            name="agent-team-guardrail",
            description="Prompt-attack filter and PII protection for the agent team",
            blocked_input_messaging="This request was blocked by the safety policy.",
            blocked_outputs_messaging="The response was blocked by the safety policy.",
            content_policy_config=bedrock.CfnGuardrail.ContentPolicyConfigProperty(
                filters_config=[
                    bedrock.CfnGuardrail.ContentFilterConfigProperty(
                        type="PROMPT_ATTACK", input_strength="HIGH", output_strength="NONE"
                    ),
                    bedrock.CfnGuardrail.ContentFilterConfigProperty(
                        type="MISCONDUCT", input_strength="MEDIUM", output_strength="MEDIUM"
                    ),
                ]
            ),
            sensitive_information_policy_config=bedrock.CfnGuardrail.SensitiveInformationPolicyConfigProperty(
                pii_entities_config=[
                    bedrock.CfnGuardrail.PiiEntityConfigProperty(type="AWS_ACCESS_KEY", action="BLOCK"),
                    bedrock.CfnGuardrail.PiiEntityConfigProperty(type="AWS_SECRET_KEY", action="BLOCK"),
                    bedrock.CfnGuardrail.PiiEntityConfigProperty(type="PASSWORD", action="BLOCK"),
                    bedrock.CfnGuardrail.PiiEntityConfigProperty(type="EMAIL", action="ANONYMIZE"),
                    bedrock.CfnGuardrail.PiiEntityConfigProperty(type="IP_ADDRESS", action="ANONYMIZE"),
                ]
            ),
        )
        guardrail_version = bedrock.CfnGuardrailVersion(
            self, "GuardrailVersion", guardrail_identifier=guardrail.attr_guardrail_id
        )

        # ---- Compute -----------------------------------------------------------
        log_group = logs.LogGroup(
            self, "Logs", retention=logs.RetentionDays.ONE_MONTH, removal_policy=RemovalPolicy.DESTROY
        )
        fn = lambda_.Function(
            self, "AgentTeamFn",
            runtime=lambda_.Runtime.PYTHON_3_12,
            architecture=lambda_.Architecture.ARM_64,
            handler="agent_team.lambda_handler.handler",
            # boto3 ships with the runtime, so only the package itself is bundled.
            code=lambda_.Code.from_asset(
                str(REPO_ROOT),
                exclude=["*", "!agent_team", "!agent_team/**", "**/__pycache__"],
            ),
            memory_size=1024,
            timeout=Duration.minutes(5),     # multi-agent runs exceed API Gateway's 29s default
            reserved_concurrent_executions=10,  # protects Bedrock quota and cost
            log_group=log_group,
            environment={
                "PROVIDER": "bedrock",
                "PRIMARY_MODEL": primary,
                "FAST_MODEL": fast,
                "GUARDRAIL_ID": guardrail.attr_guardrail_id,
                "GUARDRAIL_VERSION": guardrail_version.attr_version,
                "PLAYBOOK_S3_URI": f"s3://{bucket.bucket_name}/playbook.json",
                "PLAYBOOK_PATH": "/tmp/playbook.json",
            },
        )

        # ---- Least-privilege IAM -------------------------------------------------
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
            resources=_model_arns(self, primary) + _model_arns(self, fast),
        ))
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:ApplyGuardrail"], resources=[guardrail.attr_guardrail_arn],
        ))
        bucket.grant_read_write(fn, "playbook.json")

        url = fn.add_function_url(auth_type=lambda_.FunctionUrlAuthType.AWS_IAM)

        # ---- Observability ---------------------------------------------------------
        def metric(name: str, stat: str = "Average", period: int = 5) -> cw.Metric:
            return cw.Metric(
                namespace=NAMESPACE, metric_name=name, dimensions_map={"Service": "agent-team"},
                statistic=stat, period=Duration.minutes(period),
            )

        cw.Dashboard(
            self, "Dashboard",
            dashboard_name="ai-agent-team",
            widgets=[
                [
                    cw.GraphWidget(title="Quality score (avg)", left=[metric("QualityScore")]),
                    cw.GraphWidget(title="Iterations per run", left=[metric("Iterations")]),
                    cw.GraphWidget(title="User rating (avg)", left=[metric("UserRating", period=60)]),
                ],
                [
                    cw.GraphWidget(title="Tokens per run", left=[metric("Tokens")]),
                    cw.GraphWidget(title="Estimated cost (USD, sum)", left=[metric("EstimatedCostUSD", "Sum", 60)]),
                    cw.GraphWidget(title="Latency p90 (ms)", left=[metric("Latency", "p90")]),
                ],
                [
                    cw.GraphWidget(title="Retries / guardrail blocks / failures", left=[
                        metric("Retries", "Sum"), metric("GuardrailBlocks", "Sum"), metric("FailedRuns", "Sum"),
                    ]),
                    cw.GraphWidget(title="PII redactions / new lessons", left=[
                        metric("PIIRedactions", "Sum"), metric("NewLessons", "Sum"),
                    ]),
                    cw.GraphWidget(title="Lambda errors / throttles", left=[
                        fn.metric_errors(), fn.metric_throttles(),
                    ]),
                ],
            ],
        )

        topic = sns.Topic(self, "Alerts")
        email = ctx("alarmEmail")
        if email:
            topic.add_subscription(subs.EmailSubscription(email))
        alarms = [
            cw.Alarm(self, "QualityDrop", metric=metric("QualityScore", period=60), threshold=0.85,
                     comparison_operator=cw.ComparisonOperator.LESS_THAN_THRESHOLD, evaluation_periods=1,
                     treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
                     alarm_description="Average quality score fell below the eval gate"),
            cw.Alarm(self, "CostSpike", metric=metric("EstimatedCostUSD", "Sum", 60),
                     threshold=float(ctx("hourlyCostAlarmUsd") or 5), evaluation_periods=1,
                     treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
                     alarm_description="Estimated Bedrock spend in the last hour is above budget"),
            cw.Alarm(self, "FailedRunsAlarm", metric=metric("FailedRuns", "Sum"), threshold=1,
                     comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
                     evaluation_periods=1, treat_missing_data=cw.TreatMissingData.NOT_BREACHING),
            cw.Alarm(self, "LambdaErrors", metric=fn.metric_errors(period=Duration.minutes(5)), threshold=1,
                     comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
                     evaluation_periods=1, treat_missing_data=cw.TreatMissingData.NOT_BREACHING),
        ]
        for alarm in alarms:
            alarm.add_alarm_action(cw_actions.SnsAction(topic))

        CfnOutput(self, "FunctionUrl", value=url.url)
        CfnOutput(self, "GuardrailId", value=guardrail.attr_guardrail_id)
        CfnOutput(self, "PlaybookBucketName", value=bucket.bucket_name)
