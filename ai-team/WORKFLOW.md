# Team Workflow

```mermaid
flowchart TD
    F[Feature request] --> A[Architect<br/>design + tasks + acceptance criteria]
    A --> T[Test engineer<br/>failing tests first]
    T --> I[Implementer<br/>smallest passing change]
    I --> RUN{Tests pass?}
    RUN -- no --> D[Debugger<br/>reproduce · isolate · fix]
    D --> RUN
    RUN -- yes --> R{Reviewer<br/>correctness · security · cost}
    R -- changes requested --> I
    R -- approved --> M[Merge]
    D -- "3 failed fix attempts" --> H[Escalate to me<br/>with findings]
    R -- "3 review rounds" --> H
    M --> L[Update PLAYBOOK.md<br/>with any new lesson]
    B[LLM platform specialist] -. consulted for AI code .-> A & I & R
```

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
