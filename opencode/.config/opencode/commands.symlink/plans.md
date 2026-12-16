---
description: List or open a plan file from ~/Plans
---

Plans directory: $HOME/Plans

Files:
!`find $HOME/Plans -type f ! -path '*/.*' | sort`

User pick: $ARGUMENTS

If $ARGUMENTS is empty, list the files (basename + path) and stop.
If it matches one file (fuzzy ok), read that file fully and follow it.
If several match, ask which one.
Do not invent a plan file that is not in the list.
