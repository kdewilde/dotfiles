---
name: orchestrator
description: "Sequentially orchestrate autonomous OpenCode coding agents across multiple Herdr workspaces. Automates workspace & pane setup, verified prompt dispatch and completion tracking, one task at a time without system overload."
license: Apache-2.0
compatibility: opencode
metadata:
  category: automation
  tools: herdr, git
  languages: python, json, bash
---

# Skill: orchestrator

## What I Do

I orchestrate multi-project coding workflows sequentially using **Herdr** and **OpenCode**, executing tasks one project at a time to prevent CPU, memory, and system thrashing.

For each item in an execution queue:
1. **Ensures Herdr Workspace:** Finds an existing workspace or creates a new one at the specified directory (`cwd`).
2. **Launches & Configures Agent:** Ensures `opencode` is running in the root pane, sets its unique agent name, and waits for initialization.
3. **Verified Prompt Dispatch:** Waits for the OpenCode input box (`Ask anything`) before submitting, verifies the agent is `working` (status or on-screen `esc interrupt`), and only resends if the input box is visibly empty.
4. **Completion Monitoring:** Watches the agent's lifecycle state until it completes (`working` -> `idle`/`done`).
5. **Sequential Handoff:** Advances automatically to the next project in the queue after a brief cooldown.

---

## When to Use Me

Use me when:
- Executing dependency upgrades, security patches, or refactoring across multiple repositories
- Managing batch tasks where parallel execution risks running out of system memory or disk I/O
- Used by skills like `renovate-workflow` to execute dependency updates across projects

I am a pure task runner. I do **not** touch Jira or any other tracker: the calling skill creates/starts tickets, and anything that should happen after the work (commit, push, close the ticket) belongs in the task's prompt.

---

## Script Location & CLI Usage

The orchestrator script is located at:
```bash
~/.config/opencode/skills/orchestrator/scripts/orchestrator.py
```

### Running the Orchestrator

```bash
python3 ~/.config/opencode/skills/orchestrator/scripts/orchestrator.py <path-to-queue.json>
```

To run in the background and follow logs:
```bash
(python3 ~/.config/opencode/skills/orchestrator/scripts/orchestrator.py /tmp/orchestrator/queue.json </dev/null >/dev/null 2>&1 &)
tail -f /tmp/orchestrator.log
```

---

## Queue JSON Specification

The input file is a JSON array of task objects:

```json
[
  {
    "name": "my-repo-node-update",
    "workspace_label": "my-repo",
    "cwd": "~/Projects/my-repo",
    "prompt_file": "/tmp/node-update/prompts/my-repo.md"
  }
]
```

### Fields:
- `name` (required): Unique identifier for the agent and task.
- `cwd` (required): Working directory for the workspace.
- `workspace_label` (optional): Herdr workspace label (defaults to `name`).
- `prompt_file` (optional): Path to a markdown file containing the prompt.
- `prompt_text` (optional): Direct prompt string if `prompt_file` is not used.
