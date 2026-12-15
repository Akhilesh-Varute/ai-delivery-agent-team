# My Development AI Team

These are the specialised AI agents I use to design, build, test and debug software, including this repository. Each agent has **one mission, clear inputs and outputs, and explicit stop rules**, the same discipline as the runtime agents in `agent_team/`.

The definitions are plain Markdown with a small front-matter header, so they work with any coding assistant that supports custom agents or system prompts.

| Agent | File | Called when |
|---|---|---|
| Architect | [agents/architect.md](agents/architect.md) | A new feature or a significant change starts |
| Implementer | [agents/implementer.md](agents/implementer.md) | A task with acceptance criteria is ready |
| Test engineer | [agents/test-engineer.md](agents/test-engineer.md) | Before and alongside implementation |
| Reviewer | [agents/reviewer.md](agents/reviewer.md) | Before anything merges |
| Debugger | [agents/debugger.md](agents/debugger.md) | A test fails or a production bug is reported |
| LLM platform specialist | [agents/llm-platform-specialist.md](agents/llm-platform-specialist.md) | Model choice and comparison, prompts, tokens, provider limits, cost |

- [WORKFLOW.md](WORKFLOW.md): how the team works together: the loop and its break conditions
- [PLAYBOOK.md](PLAYBOOK.md): the lessons the team has accumulated; every agent reads it first
