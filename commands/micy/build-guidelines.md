---
description: Build code review guidelines from PR history by analyzing review comment patterns
allowed-tools: Bash, Read, Write, Glob, Grep, Task, WebFetch, AskUserQuestion, mcp__ms-office-suite__*
---

# Micy Build Review Guidelines

Generate `~/.micy/review-guidelines.md` by analyzing patterns from your team's PR review history.

## Arguments
$ARGUMENTS

Parse `--prs=N` to set how many PRs to analyze (default: 20).

## Step 1: Authenticate & Fetch PR Review Comments

### IMPORTANT: Windows Compatibility Rules

**These rules prevent failures on Windows systems:**

1. **NEVER pipe curl output directly to python** for JSON parsing. It fails silently on Windows (empty stdin). Instead, **always save curl responses to files first**, then read/parse them separately.
2. **NEVER use bash for-loops with Windows backslash paths**. They cause syntax errors due to backslash escaping. Instead, **use a Python script** to iterate and fetch multiple items.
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

### Step 1c: Fetch Recent Completed PRs (save to file, then read)

**CRITICAL: Always use `-o <file>` to save responses. Never pipe curl to python.**

```bash
# Create temp directory
SCRATCHPAD="<scratchpad_directory>/build_guidelines"
mkdir -p "$SCRATCHPAD"

# Fetch recent completed PRs - save to file
curl -s --max-time 30 \
  -o "$SCRATCHPAD/pr_list.json" \
  -w "HTTP:%{http_code} SIZE:%{size_download}" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  "${ORG}/${PROJECT}/_apis/git/pullrequests?searchCriteria.status=completed&\$top=${N}&api-version=7.1"
```

Then use the **Read tool** to examine `$SCRATCHPAD/pr_list.json`.

### Step 1d: Fetch Review Threads for Each PR

**CRITICAL: Use a Python script to fetch threads for multiple PRs. Do NOT use bash for-loops with Windows paths.**

Write a Python script to the scratchpad directory, then execute it:

```python
# fetch_pr_threads.py - Fetches review threads for multiple PRs
import urllib.request, os, ssl, json

token = os.environ.get('ADO_TOKEN', '')
if not token:
    token_path = os.path.join(os.environ.get('TEMP', os.path.expanduser('~')), 'ado_token.txt')
    token = open(token_path).read().strip()

outdir = r"{SCRATCHPAD}\pr_threads"
os.makedirs(outdir, exist_ok=True)

# List of (repo_id, pr_id) tuples from pr_list.json
prs = [
    ("{REPO_ID}", "{PR_ID}"),
    # ... parsed from pr_list.json
]

ctx = ssl.create_default_context()
for repo_id, pr_id in prs:
    url = f"{ORG}/{PROJECT}/_apis/git/repositories/{repo_id}/pullRequests/{pr_id}/threads?api-version=7.1"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        resp = urllib.request.urlopen(req, context=ctx, timeout=15)
        content = resp.read()
        outpath = os.path.join(outdir, f"threads_{pr_id}.json")
        with open(outpath, 'wb') as f:
            f.write(content)
        print(f"OK {len(content):>6} bytes: PR #{pr_id}")
    except Exception as e:
        print(f"FAIL: PR #{pr_id} - {e}")
```

Steps:
1. Save the token: `TOKEN=$(az account get-access-token ...) && python -c "import os; open(os.path.join(os.environ.get('TEMP',''), 'ado_token.txt'), 'w').write('$TOKEN')"`
2. Write the Python script to `$SCRATCHPAD/fetch_pr_threads.py` using the Write tool
3. Execute: `python "$SCRATCHPAD/fetch_pr_threads.py"`
4. Read fetched thread files using the Read tool

Filter threads: skip `isDeleted=true` and `comments[0].commentType=system`. Extract author, file, content, and status for human review comments.

### Alternative: az CLI (slower but simpler)

```bash
az repos pr list --status completed --top <N> --output json
```

Collect:
- Comment author
- Comment content
- File path
- Whether it was resolved
- PR ID for grouping

## Step 2: Analyze Patterns

Analyze all collected comments to extract reusable patterns in these categories:

1. **Coding Standards**: Code style, formatting, best practices
2. **Security Guidelines**: Vulnerabilities, auth, data protection, secrets
3. **Naming Conventions**: Variable/function/class naming patterns
4. **Testing Requirements**: Unit tests, coverage, test quality
5. **Architectural Guidelines**: Design patterns, organization
6. **Performance Guidelines**: Optimization, efficiency, caching
7. **Telemetry & Logging**: Logging practices, metrics, tracing
8. **Code Modularity**: Reusability, dependencies, SOLID principles
9. **Documentation**: Comments, docs, API documentation
10. **Error Handling**: Exception handling, resilience, retry logic

For each guideline:
- Create a clear, actionable rule
- Extract concrete code examples from actual comments
- Mark as **[MUST HAVE]** if critical (blocking, repeated, uses "always"/"never"/"must")

## Step 3: Generate Guidelines File

Create `~/.micy/review-guidelines.md` with this structure:

```markdown
# Code Review Guidelines

> Generated by Micy AI Engineer
> Analyzed **N** review comments from **M** pull requests

---

## MUST HAVE Guidelines (Critical)
[Items marked as must-have from all categories]

## Coding Standards
[Guidelines with examples]

## Security Guidelines
[Guidelines with SFI mapping]

## Performance Guidelines
[Guidelines]

## Telemetry & Logging Guidelines
[Guidelines]

## Code Modularity Guidelines
[Guidelines]

## Naming Conventions
[Guidelines]

## Testing Requirements
[Guidelines]

## Architectural Guidelines
[Guidelines]

## Documentation Guidelines
[Guidelines]

## Error Handling Guidelines
[Guidelines]

---

## Learned Patterns
<!-- LEARNED_PATTERNS_START -->
[Patterns will be added from future reviews]
<!-- LEARNED_PATTERNS_END -->

## Review Statistics
| Metric | Value |
|--------|-------|
| Generated On | <date> |
| PRs Analyzed | M |
| Comments Analyzed | N |
| Patterns Extracted | P |
| Must-Have Rules | Q |
```

## Step 4: Present Results

Show:
- Number of PRs analyzed
- Number of comments processed
- Number of patterns extracted
- Number of must-have rules
- Path to generated file

## Step 5: Offer Next Actions

Ask the user:
1. Open and review the generated guidelines
2. Run a code review using these guidelines
3. Customize specific sections
