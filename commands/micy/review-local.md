---
description: Review uncommitted local changes using multi-agent analysis (bugs, security, DRY, tests)
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, Task, AskUserQuestion
---

# Micy Local Code Review

Review uncommitted local changes with multi-agent analysis.

## Arguments
$ARGUMENTS

## Step 1: Determine Scope

Parse arguments to determine what to review:
- `staged` - Only staged changes (`git diff --cached`)
- `unstaged` - Only unstaged changes (`git diff`)
- `all` - Both staged and unstaged (`git diff HEAD`)
- Default if empty: `all`

Also check for `--guidelines=<path>` flag.

## Step 2: Get Changes

```bash
# For 'all' scope:
git diff HEAD --name-only
git diff HEAD --stat
git diff HEAD
```

```bash
# For 'staged' scope:
git diff --cached --name-only
git diff --cached
```

```bash
# For 'unstaged' scope:
git diff --name-only
git diff
```

If no changes found, inform the user and exit.

## Step 3: Load Review Guidelines

Check for guidelines files in priority order:
1. If `--guidelines=<path>` specified, use that
2. `~/.micy/review-guidelines.md`
3. `.micy/review-guidelines.md`
4. `.github/REVIEW_GUIDELINES.md`
5. `.github/CONTRIBUTING.md`
6. `CONTRIBUTING.md`
7. `.github/copilot-instructions.md`

## Step 4: Read Changed Files

For each changed file, read the full current content to understand context:
```bash
git diff HEAD -- <file>
```

Also read the full file content for better understanding.

## Step 5: Multi-Agent Review

Run the same 4 specialized review passes as the PR review:

### Pass 1: Bugs & Code Quality
Focus on logic errors, runtime issues, missing error handling, intent alignment.
ONLY comment on CHANGED lines.

### Pass 2: Security Review (SFI Mapped)
Focus on SQL injection, XSS, hardcoded secrets, auth issues, data exposure.
Map each finding to SFI Pillar + Principle.

### Pass 3: Duplicate Code Detection
Find within-file and cross-file duplicates in the changes.
Provide complete refactored solutions.

### Pass 4: Unit Test Suggestions
Write COMPLETE, RUNNABLE unit tests for changed code.
Use the project's testing framework.

## Step 6: Present Results

**CRITICAL: Wait for ALL 4 passes to complete, then present a single combined output.**

Use text-based severity markers only -- `[CRITICAL]`, `[WARNING]`, `[SUGGESTION]`, `[TEST]`. Do NOT use emoji icons.

```
### [CRITICAL] {N}. `filename` (Line N)
**File:** `path/to/file`
[Issue description]
**Suggested Fix:**
```[lang]
[code]
```
```

Show summary table with counts by severity.

## Step 7: Offer Next Actions

Ask the user:
1. Apply suggested fixes
2. Stage/commit the changes
3. Run a deeper review on specific files
4. Build review guidelines from this review
