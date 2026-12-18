---
name: hunk
description: Inspect and control live Hunk interactive terminal diff review sessions, navigate hunks/lines, add review comments and highlights, or build Hunk extensions. Use when the user mentions hunk, terminal diff review, live hunk sessions, or hunk commands.
---

# Hunk Skill Loader

This skill connects opencode to the bundled Hunk documentation and session controls.

## How to Load the Hunk Skill

When this skill is triggered, dynamically resolve and read the current Hunk skill definition:

1. **Resolve the path to the bundled skill**:
   - For diff reviews and session control (default): Run `hunk skill path` (or `hunk skill path review`).
   - For writing or modifying Hunk extensions: Run `hunk skill path extensions`.

2. **Read the skill content**:
   - Use the `read` tool to load the file at the resolved path (e.g. `~/.hunk/skills/hunk-review/SKILL.md` or `~/.hunk/skills/hunk-extensions/SKILL.md`).

3. **Follow the instructions**:
   - Adhere strictly to the workflows, session selection patterns, and command references defined in the loaded skill file.

## Key Rules for Hunk Sessions

- **Do NOT launch interactive TUI commands**: Hunk's interactive UI is for the user. Never execute `hunk diff`, `hunk show`, or interactive commands directly.
- **Use daemon CLI commands**: Control and inspect live sessions using `hunk session *` commands (`hunk session list`, `hunk session get`, `hunk session review`, `hunk session navigate`, `hunk session comment`, `hunk session highlight`, etc.).
- **If no session exists**: Ask the user to launch Hunk in their terminal first.
