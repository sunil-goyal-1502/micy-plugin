---
description: Analyze an Azure DevOps bug with multi-agent workflow - root cause analysis, fix planning, implementation, and review
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, Task, WebFetch, AskUserQuestion, mcp__ms-office-suite__*
---

# Micy Bug Fix (Multi-Agent)

Analyze and fix a bug using a multi-agent workflow: Analyze -> Plan -> Implement -> Review.

## Arguments
$ARGUMENTS

## Step 1: Get Bug Details

Parse the arguments:
- If an ADO work item ID is provided (number), fetch it
- If an ADO URL is provided (contains `_workitems/edit/`), parse org/project/ID from the URL
- If empty, use `ms_work_items` MCP tool to show the user's assigned bugs and let them pick one

### IMPORTANT: Windows Compatibility Rules

**These rules prevent failures on Windows systems:**

1. **NEVER pipe curl output directly to python** for JSON parsing. It fails silently on Windows (empty stdin). Instead, **always save curl responses to files first**, then read/parse them separately.
2. **NEVER use bash for-loops with Windows backslash paths**. They cause syntax errors due to backslash escaping. Instead, **use a Python script** to iterate and fetch multiple files.
3. **NEVER use `/tmp/` for temporary files**. It doesn't exist on native Windows Python. Instead, **use the scratchpad directory** provided by Claude Code, or `$TEMP` / `os.environ['TEMP']` in Python.
4. **Always save API responses to the scratchpad directory**, then use the **Read tool** to examine them.
5. **Use absolute paths for `.micy/config.json`**. The working directory may be `C:\WINDOWS\system32`. Use `$HOME/.micy/config.json` or `C:\Users\<username>\.micy\config.json`.

### Step 1a: Read Config

Read the `~/.micy/config.json` file using the **Read tool** (NOT `cat`). Check common locations:
- `~/.micy/config.json` (home directory)
- `.micy/config.json` (current directory)

Extract `organization` and `project` from the config.

### Step 1b: Get Bearer Token

```bash
TOKEN=$(az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798 --query accessToken -o tsv)
```

If token fetch fails, tell user to run `/micy:setup` or `az login`.

### Step 1c: Fetch Bug via REST API (save to file, then read)

**CRITICAL: Always use `-o <file>` to save responses. Never pipe curl to python.**

```bash
# Create temp directory for bug data
SCRATCHPAD="<scratchpad_directory>/bug_fix"
mkdir -p "$SCRATCHPAD"

# Fetch bug details - save to file
curl -s --max-time 30 \
  -o "$SCRATCHPAD/bug_details.json" \
  -w "HTTP:%{http_code} SIZE:%{size_download}" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  "${ORG}/${PROJECT}/_apis/wit/workitems/${BUG_ID}?api-version=7.0&\$expand=all"
```

Then use the **Read tool** to examine `$SCRATCHPAD/bug_details.json`.

### Alternative: az CLI (slower but simpler)

```bash
az boards work-item show --id <BUG_ID> --output json
```

### Alternative: MCP

Use `ms_work_items` MCP tool to list assigned bugs.

### Extract from response:
- Bug title (`fields.System.Title`)
- Description (`fields.System.Description`)
- Repro steps (`fields.Microsoft.VSTS.TCM.ReproSteps`)
- Stack trace (from description or custom fields)
- Severity (`fields.Microsoft.VSTS.Common.Severity`)
- Priority (`fields.Microsoft.VSTS.Common.Priority`)
- Attached files/links

## Step 2: Initialize Memory Bank

Create or load `~/.micy/memory_bank.md`. Log: `Task created: Bug fix for #<BUG_ID> - <title>`

## Step 3: Agent 1 - Bug Analysis

Act as an expert bug analyst. Analyze the bug:

1. **Root Cause Analysis**
   - What is the likely root cause?
   - What component(s) are affected?
   - Is this a regression? Data issue? Logic error?

2. **Impact Assessment**
   - What functionality is affected?
   - How many users are impacted?
   - Is there a workaround?

3. **Affected Components**
   - Which files/modules are likely involved?
   - Search the codebase for relevant code:
   ```bash
   # Search for relevant code based on stack trace or keywords
   ```

4. **Recommended Fix Approach**
   - What's the safest way to fix this?
   - Any risks with the proposed approach?

Log decision: "Identified root cause for bug: <title>"

## Step 4: Agent 2 - Fix Planning

Act as a technical project planner. Create a fix plan:

### Plan Template:
```
## Overview
Brief summary of the approach

## Prerequisites
What needs to be in place

## Step-by-Step Plan
### Step 1: [Title]
- **What:** Description
- **Why:** Reasoning
- **How:** Instructions

### Step 2: ...

## Risk Assessment
| Risk | Impact | Mitigation |
|------|--------|------------|

## Success Criteria
How to verify the fix works
```

Log decision: "Fix plan created for bug: <title>"

## Step 5: Agent 3 - Implementation

Act as an expert developer. Implement the fix:

1. Read the affected files
2. Make the minimum necessary changes
3. Ensure backward compatibility
4. Add proper error handling
5. Include inline comments explaining the fix

Present the changes using `Edit` tool or show diffs.

Log decision: "Implemented fix for: <target_file>"

## Step 6: Agent 4 - Code Review

Act as a code reviewer. Review the fix:

1. Does the fix address the root cause?
2. Are there any side effects?
3. Is error handling adequate?
4. Are there edge cases not covered?
5. Should tests be added?

Present review findings using the standard Micy format.

## Step 7: Summary

```
## Bug Fix Summary

**Bug:** #<ID> - <title>

| Step | Status |
|------|--------|
| Bug Analysis | Done |
| Fix Plan | Done |
| Implementation | Done |
| Code Review | Done |

### Agent Memory Bank
[Show decisions made and any errors encountered]
```

## Step 8: Offer Next Actions

Ask the user:
1. Apply the fix to the codebase
2. Create a new branch and commit
3. Create a PR for the fix
4. Run tests
5. Add unit tests for the fix
