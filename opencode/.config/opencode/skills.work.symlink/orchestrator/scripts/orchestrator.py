#!/usr/bin/env python3
"""
Sequential Herdr Orchestrator for Multi-Project Coding Agent Workflows.

Executes autonomous tasks one project at a time in Herdr workspaces,
ensuring zero system overload. Automatically creates and manages
workspace panes, launches OpenCode agents, dispatches verified prompts,
and monitors completion before advancing to the next queued item.
Pure task runner: any ticket/issue tracking is the caller's (or the prompt's) job.
"""

import json
import os
import subprocess
import sys
import time

LOG_FILE = os.environ.get("ORCHESTRATOR_LOG", "/tmp/orchestrator.log")

def log(msg):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

def get_pane_info(pane_id):
    try:
        res = subprocess.run(["herdr", "pane", "get", pane_id], capture_output=True, text=True, timeout=10)
        data = json.loads(res.stdout)
        return data.get("result", {}).get("pane", {})
    except Exception as e:
        log(f"Error getting pane {pane_id}: {e}")
        return {}

def ensure_workspace_and_pane(label, cwd):
    """Finds or creates a Herdr workspace for the repo, returning root pane ID."""
    try:
        res = subprocess.run(["herdr", "workspace", "list"], capture_output=True, text=True, timeout=10)
        data = json.loads(res.stdout)
        for ws in data.get("result", {}).get("workspaces", []):
            if ws.get("label") == label or ws.get("worktree", {}).get("repo_name") == label:
                ws_id = ws.get("workspace_id")
                panes_res = subprocess.run(["herdr", "pane", "list", "--workspace", ws_id], capture_output=True, text=True, timeout=10)
                p_data = json.loads(panes_res.stdout)
                panes = p_data.get("result", {}).get("panes", [])
                if panes:
                    return panes[0].get("pane_id")
    except Exception as e:
        log(f"Error checking workspaces: {e}")

    log(f"Creating new Herdr workspace '{label}' in {cwd}...")
    res = subprocess.run(["herdr", "workspace", "create", "--cwd", cwd, "--label", label, "--no-focus"], capture_output=True, text=True, timeout=15)
    data = json.loads(res.stdout)
    return data.get("result", {}).get("root_pane", {}).get("pane_id")

OPENCODE_INPUT_MARKER = "Ask anything"
OPENCODE_WORKING_MARKER = "esc interrupt"

def read_visible(pane_id):
    try:
        res = subprocess.run(["herdr", "pane", "read", pane_id, "--source", "visible"], capture_output=True, text=True, timeout=10)
        return res.stdout
    except Exception:
        return ""

def wait_for_opencode_input(pane_id, timeout_ms=30000):
    """opencode's Herdr plugin reports idle before the TUI input box accepts
    text; prompts sent in that window are silently dropped. Wait for the
    input placeholder to render before prompting."""
    res = subprocess.run(
        ["herdr", "pane", "wait-output", pane_id, "--source", "visible", "--match", OPENCODE_INPUT_MARKER, "--timeout", str(timeout_ms)],
        capture_output=True, text=True, timeout=timeout_ms / 1000 + 5,
    )
    if res.returncode != 0:
        log(f"  -> input box not detected in {pane_id} within {timeout_ms}ms: {res.stderr.strip()}")
    time.sleep(1)

def ensure_opencode_running(pane_id, name):
    p = get_pane_info(pane_id)
    if p.get("agent") == "opencode":
        try:
            subprocess.run(["herdr", "agent", "rename", pane_id, name], capture_output=True, text=True, timeout=5)
        except Exception:
            pass
        return True
    
    log(f"Starting opencode in pane {pane_id} for agent '{name}' via herdr agent start...")
    res = subprocess.run(["herdr", "agent", "start", name, "--kind", "opencode", "--pane", pane_id], capture_output=True, text=True, timeout=40)
    if res.returncode == 0:
        wait_for_opencode_input(pane_id)
        log(f"Opencode running in {pane_id} as '{name}' and ready for input.")
        return True
    
    log(f"Falling back to pane run opencode in {pane_id} for agent '{name}'...")
    subprocess.run(["herdr", "pane", "run", pane_id, "opencode"], timeout=10)
    
    for _ in range(15):
        time.sleep(3)
        p = get_pane_info(pane_id)
        if p.get("agent") == "opencode":
            try:
                subprocess.run(["herdr", "agent", "rename", pane_id, name], capture_output=True, text=True, timeout=5)
            except Exception:
                pass
            wait_for_opencode_input(pane_id)
            log(f"Opencode running in {pane_id} as '{name}' and ready for input.")
            return True
            
    return False

def dispatch_prompt_with_verification(pane_id, name, prompt_text):
    for attempt in range(1, 5):
        log(f"Dispatching prompt to agent '{name}' (attempt {attempt})...")
        res = subprocess.run(["herdr", "agent", "prompt", name, prompt_text], capture_output=True, text=True, timeout=15)
        if res.returncode != 0:
            log(f"  -> herdr prompt error: {res.stderr.strip()}")
        
        # `working` can lag 20s+ on a fresh session, so allow ~30s and also
        # accept the on-screen busy marker as proof of delivery.
        for _ in range(10):
            time.sleep(3)
            p = get_pane_info(pane_id)
            status = p.get("agent_status", "unknown")
            if status in ("working", "blocked") or OPENCODE_WORKING_MARKER in read_visible(pane_id):
                log(f"Prompt verified: agent '{name}' is now actively WORKING (status={status}).")
                return True

        # Only resend when the prompt was visibly dropped (empty input box);
        # otherwise a resend would submit the prompt twice.
        if OPENCODE_INPUT_MARKER not in read_visible(pane_id):
            log(f"Agent '{name}' not confirmed working, but input box is not empty; not resending. Check the pane manually.")
            return False

        log(f"Prompt to '{name}' was dropped (input box empty) after attempt {attempt}. Retrying...")
        wait_for_opencode_input(pane_id)
        
    return False

def wait_for_agent_completion(pane_id, name):
    log(f"Waiting for agent '{name}' ({pane_id}) to complete...")
    saw_working = False
    
    while True:
        p = get_pane_info(pane_id)
        status = p.get("agent_status", "unknown")
        
        if status == "working":
            saw_working = True
        elif status == "blocked":
            log(f"Agent '{name}' is BLOCKED (waiting on approval/input in Herdr).")
        elif status in ("idle", "done"):
            if saw_working:
                log(f"Agent '{name}' completed work (status={status}).")
                break
        
        time.sleep(10)

def run_task(task_info):
    name = task_info["name"]
    cwd = os.path.expanduser(task_info["cwd"])
    prompt_file = task_info.get("prompt_file")
    prompt_text = task_info.get("prompt_text")

    log(f"\n==========================================")
    log(f"Processing task '{name}' in {cwd}")
    log(f"==========================================")

    pane_id = task_info.get("pane")
    if not pane_id:
        workspace_label = task_info.get("workspace_label", name)
        pane_id = ensure_workspace_and_pane(workspace_label, cwd)

    if prompt_file and os.path.exists(prompt_file):
        with open(prompt_file, "r") as f:
            prompt_content = f.read()
    elif prompt_text:
        prompt_content = prompt_text
    else:
        log(f"ERROR: No valid prompt supplied for {name}. Skipping.")
        return False

    ensure_opencode_running(pane_id, name)
    dispatched = dispatch_prompt_with_verification(pane_id, name, prompt_content)
    if not dispatched:
        log(f"ERROR: Could not verify working state for {name}. Pausing.")
        return False

    wait_for_agent_completion(pane_id, name)

    log(f"--- Successfully finished '{name}' ---\n")
    return True

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--help", "-h"):
        print("Usage: orchestrator.py [queue_json_file]")
        sys.exit(0)

    queue_file = sys.argv[1] if len(sys.argv) > 1 else "/tmp/orchestrator/queue.json"
    if not os.path.exists(queue_file):
        log(f"Queue file '{queue_file}' not found. Exiting.")
        sys.exit(1)

    with open(queue_file, "r") as f:
        queue = json.load(f)

    log(f"Loaded queue of {len(queue)} task(s) from {queue_file}.")
    for idx, task in enumerate(queue, 1):
        log(f"Starting item {idx}/{len(queue)}: {task.get('name')}")
        run_task(task)
        time.sleep(5)

    log("=== All tasks in orchestrator queue completed! ===")
