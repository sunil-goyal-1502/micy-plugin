---
description: Address existing PR review comments by analyzing, triaging, and suggesting/applying fixes
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, Task, WebFetch, AskUserQuestion, mcp__ms-office-suite__*
---

# Micy Address PR Review Comments

Analyze existing review comments on a PR and suggest fixes for each.

## Arguments
$ARGUMENTS

## Step 1: Get PR and Comments

Parse the ADO PR URL from arguments. Extract org, project, repo, PR ID.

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

Extract `organization` and `project` from the config. These may be overridden by values parsed from the PR URL.

### Step 1b: Get Bearer Token

```bash
TOKEN=$(az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798 --query accessToken -o tsv)
```

If token fetch fails, tell user to run `/micy:setup` or `az login`.

### Step 1c: Fetch PR Details and Review Threads (save to file, then read)

**CRITICAL: Always use `-o <file>` to save responses. Never pipe curl to python.**

```bash
# Create temp directory
SCRATCHPAD="<scratchpad_directory>/address_review"
mkdir -p "$SCRATCHPAD"

# Fetch PR details - save to file
curl -s --max-time 30 \
  -o "$SCRATCHPAD/pr_details.json" \
  -w "HTTP:%{http_code} SIZE:%{size_download}" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  "${ORG}/${PROJECT}/_apis/git/repositories/${REPO}/pullRequests/${PR_ID}?api-version=7.1"
```

Then use the **Read tool** to examine `$SCRATCHPAD/pr_details.json`.

```bash
# Fetch review comment threads - save to file
curl -s --max-time 30 \
  -o "$SCRATCHPAD/pr_threads.json" \
  -w "HTTP:%{http_code}" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  "${ORG}/${PROJECT}/_apis/git/repositories/${REPO}/pullRequests/${PR_ID}/threads?api-version=7.1"
```

Then use the **Read tool** to examine `$SCRATCHPAD/pr_threads.json`. Filter threads: skip `isDeleted=true` and `comments[0].commentType=system`.

### Step 1d: Fetch File Contents for Affected Files

**CRITICAL: Handle both active and completed (merged) PRs.**

For **active PRs** (branch still exists), use:
```
versionDescriptor.versionType=branch&versionDescriptor.version=${SOURCE_BRANCH_NAME}
```

For **completed/merged PRs** (branch deleted after squash merge), use the **source commit hash** from `lastMergeSourceCommit.commitId`:
```
versionDescriptor.versionType=commit&versionDescriptor.version=${LAST_MERGE_SOURCE_COMMIT_ID}
```

**Use a Python script to fetch files (not bash for-loops).** See `/micy:review` for the Python fetch script template.

### Alternative: az CLI (slower but simpler)

```bash
az repos pr show --id <PR_ID> --output json
```

## Step 2: Categorize Comments

For each active (non-resolved) review comment:

Analyze and categorize:
- **fix**: Can be addressed with a code change
- **skip**: Subjective/style preference, disagree with reviewer
- **needs-info**: Need more context from reviewer

Present the triage:

```
## PR Review Comments Triage

| # | Author | File | Comment | Decision | Reasoning |
|---|--------|------|---------|----------|-----------|
| 1 | @reviewer | file.ts:42 | "Add null check" | fix | Valid - null ref possible |
| 2 | @reviewer | file.ts:85 | "Use const" | skip | Style preference |
| 3 | @reviewer | api.ts:20 | "Why this approach?" | needs-info | Need clarification |
```

## Step 3: Generate Fixes

For each comment marked as "fix":

1. Read the affected file
2. Understand the reviewer's concern
3. Generate a minimal, correct fix
4. Show the proposed change as a diff

```
### Fix for Comment #1: "Add null check" (file.ts:42)

**Reviewer:** @name
**Decision:** Fix
**Reasoning:** Valid concern - `user` could be null when session expires

**Proposed Change:**
```typescript
// Before:
const name = user.displayName;

// After:
const name = user?.displayName ?? 'Unknown';
```
```

## Step 4: Generate Reply Suggestions

For each comment:
- **fix**: "Good catch! Fixed in the latest commit. Added null check for the user object."
- **skip**: "Thanks for the feedback. I prefer the current approach because [reason]. Happy to discuss further."
- **needs-info**: "Could you elaborate on what you'd like to see here? I chose this approach because [reason]."

## Step 5: Present Summary

```
## Address Review Summary

| Decision | Count |
|----------|-------|
| Fix | N |
| Skip | N |
| Needs Info | N |
| **Total** | **N** |

### Proposed Fixes
[List of all fixes with diffs]

### Suggested Replies
[List of reply suggestions for each comment]
```

## Step 6: Post Replies to ADO (Optional)

If the user chooses to post replies, use the ADO REST API to reply to each thread.

**CRITICAL: Use a Python script to post multiple replies. Do NOT use bash for-loops with Windows paths.**

Write a Python script to the scratchpad directory that posts all replies:

```python
# post_replies.py - Posts reply comments to PR threads
import urllib.request, os, ssl, json

token = os.environ.get('ADO_TOKEN', '')
if not token:
    token_path = os.path.join(os.environ.get('TEMP', os.path.expanduser('~')), 'ado_token.txt')
    token = open(token_path).read().strip()

replies = [
    {"thread_id": "THREAD_ID", "text": "REPLY_TEXT", "status": 4},
    # ... one per comment to reply to
]

ctx = ssl.create_default_context()
for r in replies:
    url = f"{ORG}/{PROJECT}/_apis/git/repositories/{REPO}/pullRequests/{PR_ID}/threads/{r['thread_id']}/comments?api-version=7.0"
    data = json.dumps({"comments": [{"content": r["text"]}], "status": r["status"]}).encode()
    req = urllib.request.Request(url, data=data, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }, method="POST")
    try:
        resp = urllib.request.urlopen(req, context=ctx, timeout=15)
        print(f"OK: Thread #{r['thread_id']}")
    except Exception as e:
        print(f"FAIL: Thread #{r['thread_id']} - {e}")
```

Thread status values: 1=Active, 2=Fixed, 3=WontFix, 4=Closed, 5=ByDesign, 6=Pending

## Step 7: Offer Next Actions

Ask the user:
1. Apply all fixes to the codebase
2. Apply specific fixes only
3. Post reply comments to ADO PR
4. Create a new commit with the fixes
5. Push the changes
