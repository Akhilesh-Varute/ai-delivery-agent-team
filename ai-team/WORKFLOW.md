# Team Workflow

<p align="center">
  <img src="../docs/diagrams/dev-team-workflow.png" alt="Development team workflow: architect, test engineer, implementer, debugger and reviewer loops with escalation after three attempts" width="560">
</p>

## Break conditions

| Loop | Continue while | Break when |
|---|---|---|
| Implement ↔ test | tests fail and the debugger has a new hypothesis | tests pass · **3 fix attempts** → escalate |
| Implement ↔ review | reviewer requests specific changes | approved · **3 review rounds** → escalate |
| Debug | each attempt narrows the cause | root cause fixed with a regression test · no new hypothesis → escalate |
| Any loop | there is a concrete next step | the same failure appears twice in a row → stop and rethink |

## Rules of engagement

1. Every agent reads `PLAYBOOK.md` before it starts.
2. Hand-offs are structured: task, acceptance criteria, files touched, test results.
3. An agent that can't meet its definition of done says so. It doesn't guess.
4. A bug isn't closed until there's a test that would have caught it.
5. Any new lesson goes into `PLAYBOOK.md`: one line, general, actionable.
