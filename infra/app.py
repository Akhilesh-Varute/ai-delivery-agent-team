#!/usr/bin/env python3
import aws_cdk as cdk

from stack import AgentTeamStack

app = cdk.App()
AgentTeamStack(app, "BedrockAgentTeam", env=cdk.Environment(region=app.node.try_get_context("region")))
app.synth()
