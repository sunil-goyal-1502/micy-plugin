---
description: Configure Azure DevOps connection with Microsoft SSO login, obtain Bearer token, and initialize workspace (mirrors VSCode Micy extension auth flow)
allowed-tools: Bash, Read, Write, Edit, AskUserQuestion, mcp__ms-office-suite__*
---

# Micy Setup

Configure Azure DevOps connection using the same authentication flow as the Micy VSCode extension.

The VSCode extension uses Microsoft SSO with scope `https://app.vssps.visualstudio.com/user_impersonation` to obtain a Bearer token, then uses it for all ADO REST API calls. In Claude Code, we replicate this using `az login` + `az account get-access-token`.

## Arguments
$ARGUMENTS

## Step 1: Check Prerequisites

First, check what tools are available:

```bash
# Check if Azure CLI is installed
az --version 2>&1 | head -3
```

```bash
# Check if already logged in
az account show --output json 2>&1
```

```bash
# Check if az devops extension is installed
az devops -h 2>&1 | head -3
```

If `az` CLI is NOT installed, inform the user:
```
Azure CLI is required for Micy authentication.
Install it from: https://learn.microsoft.com/en-us/cli/azure/install-azure-cli

Alternatively, you can use a Personal Access Token (PAT) - see below.
```

## Step 2: Check Existing Configuration

```bash
# Check for existing .micy config
cat .micy/config.json 2>/dev/null
```

If config exists, show current settings and ask if they want to reconfigure.

## Step 3: Get ADO Organization URL

Ask the user using AskUserQuestion:
- **Organization URL**: `https://dev.azure.com/your-org` or `https://your-org.visualstudio.com`
- **Default Project** (optional): Will be inferred from PR/Bug URLs if not provided

## Step 4: Azure Login (Microsoft SSO)

This is the critical step - matching the VSCode extension's auth flow.

### Method A: Azure CLI (Recommended - mirrors VSCode Microsoft SSO)

```bash
# Interactive Azure login - opens browser for Microsoft SSO
# This is equivalent to vscode.authentication.getSession('microsoft', [...], { createIfNone: true })
az login --allow-no-subscriptions
```

After successful login, get an access token specifically for Azure DevOps:

```bash
# Get Bearer token for Azure DevOps (resource ID: 499b84ac-1321-427f-aa17-267ca6975798)
# This matches the VSCode extension's scope: https://app.vssps.visualstudio.com/user_impersonation
az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798 --query accessToken -o tsv
```

Store the token for subsequent API calls. **IMPORTANT**: The token expires (typically 1 hour). Commands should refresh it before use.

### Method B: Personal Access Token (PAT) - Fallback

If `az` CLI is not available, ask for a PAT:
- Go to `https://dev.azure.com/{org}/_usersSettings/tokens`
- Create a token with scopes: `Code (Read & Write)`, `Work Items (Read)`, `Pull Requests (Read & Write)`

Store as Base64 encoded: `echo -n ":{PAT}" | base64`

### Method C: Microsoft SSO via MCP

If the `ms-office-suite` MCP is available:
```
Use ms_login tool to authenticate
Then verify with ms_status
```

## Step 5: Test Connection

Test the connection using a direct REST API call (exactly as the VSCode extension does):

```bash
# Get fresh token
TOKEN=$(az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798 --query accessToken -o tsv)

# Test: list projects (matches SetupWizard.testConnection() in VSCode extension)
curl -s -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  "${ORG_URL}/_apis/projects?api-version=7.0&\$top=5" | python -m json.tool 2>/dev/null || echo "Install python for JSON formatting"
```

If successful, show: `Connected! Found N accessible project(s). Signed in as <user>.`

Also verify with:
```bash
# Show current user
az account show --query user.name -o tsv
```

## Step 6: Configure `az devops` Defaults

```bash
# Set defaults so az devops commands work without --org/--project flags
az devops configure --defaults organization="${ORG_URL}" project="${PROJECT}"
```

Install the devops extension if not present:
```bash
az extension add --name azure-devops 2>/dev/null
```

## Step 7: Initialize Workspace

Create `~/.micy/` directory structure and install scripts:

```bash
mkdir -p ~/.micy/scripts
```

### Write Config

Write `~/.micy/config.json`:
```json
{
    "organization": "<ORG_URL>",
    "project": "<PROJECT>",
    "authMethod": "az-cli",
    "adoResourceId": "499b84ac-1321-427f-aa17-267ca6975798",
    "setupDate": "<ISO_DATE>",
    "setupUser": "<az account show user>",
    "version": "1.0.0"
}
```

### Install Scripts

Write the `pr_data_collector.py` script to `~/.micy/scripts/pr_data_collector.py` using the Write tool. The script content is included in the plugin at `scripts/pr_data_collector.py` -- read it and write it to `~/.micy/scripts/`.

Alternatively, if the plugin is installed at a known path, copy from there:
```bash
cp "$HOME/.claude/plugins/cache/micy/scripts/pr_data_collector.py" "$HOME/.micy/scripts/"
```

### Write Token Helpers

Write `~/.micy/get-token.sh`:
```bash
#!/bin/bash
# Micy ADO Token Helper - refreshes Bearer token for Azure DevOps API calls
# Usage: TOKEN=$(bash ~/.micy/get-token.sh)
az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798 --query accessToken -o tsv 2>/dev/null
```

Write `~/.micy/get-token.ps1`:
```powershell
# Micy ADO Token Helper - refreshes Bearer token for Azure DevOps API calls
# Usage: $token = & ~/.micy/get-token.ps1
az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798 --query accessToken -o tsv 2>$null
```

### Initialize Memory Bank

The memory bank is auto-created by `pr_data_collector.py` on first run. No manual initialization needed.

## Step 8: Verify Full Setup

Run a comprehensive test:

```bash
# 1. Get fresh token
TOKEN=$(az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798 --query accessToken -o tsv)

# 2. List projects
echo "=== Projects ==="
curl -s -H "Authorization: Bearer $TOKEN" "${ORG_URL}/_apis/projects?api-version=7.0&\$top=3" 2>/dev/null

# 3. List recent PRs (if project specified)
echo "=== Recent PRs ==="
curl -s -H "Authorization: Bearer $TOKEN" "${ORG_URL}/${PROJECT}/_apis/git/pullrequests?searchCriteria.status=active&\$top=3&api-version=7.1" 2>/dev/null
```

Or using `az` commands:
```bash
az repos pr list --status active --top 3 --output table
```

## Step 9: Optional Setup

Ask the user if they want to:
1. **Build review guidelines** from PR history (`/micy:build-guidelines`)
2. **Analyze the repository** (`/micy:analyze`)
3. **Add `.micy/` to `.gitignore`** (recommended - keep token helpers and memory bank local)

```bash
# Add .micy to gitignore (except review-guidelines.md which should be shared)
echo -e "\n# Micy AI Engineer\n.micy/*\n!.micy/review-guidelines.md" >> .gitignore
```

## Step 10: Show Configuration Summary

```
# Micy Setup Complete

| Setting | Value |
|---------|-------|
| Organization | <org_url> |
| Default Project | <project or "auto-infer from URLs"> |
| Auth Method | Azure CLI (Microsoft SSO) |
| Signed In As | <user_name> |
| Token Refresh | ~/.micy/get-token.sh |
| Review Guidelines | <found/created/not found> |
| Memory Bank | Auto-initialized on first run |
| az devops extension | <installed/not installed> |

## Authentication Notes

Your auth uses the same flow as the Micy VSCode extension:
- **VSCode**: `vscode.authentication.getSession('microsoft', ['https://app.vssps.visualstudio.com/user_impersonation'])`
- **Claude Code**: `az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798`

Both produce a Bearer token for the same Azure DevOps API.

Token auto-refreshes via `az` CLI. If you see auth errors:
1. Run `az login` to re-authenticate
2. Or run `/micy:setup` to reconfigure

## Next Steps
- `/micy:review <PR-URL>` - Review a PR
- `/micy:bug <BUG-ID>` - Analyze and fix a bug
- `/micy:task <description>` - Plan and execute a task
- `/micy:analyze` - Analyze this repository
```

## ADO REST API Quick Reference

These are the same endpoints the VSCode extension uses with the Bearer token:

| API | Endpoint |
|-----|----------|
| List Projects | `GET {org}/_apis/projects?api-version=7.0` |
| Get Work Item | `GET {org}/{project}/_apis/wit/workitems/{id}?api-version=7.0` |
| List PRs | `GET {org}/{project}/_apis/git/pullrequests?api-version=7.1` |
| Get PR | `GET {org}/{project}/_apis/git/repositories/{repo}/pullRequests/{id}?api-version=7.1` |
| PR Threads | `GET {org}/{project}/_apis/git/repositories/{repo}/pullRequests/{id}/threads?api-version=7.1` |
| PR Diff | `GET {org}/{project}/_apis/git/repositories/{repo}/pullRequests/{id}/iterations/{iterationId}/changes?api-version=7.1` |
| Get File | `GET {org}/{project}/_apis/git/repositories/{repo}/items?path={path}&api-version=7.1` |
| Post Comment | `POST {org}/{project}/_apis/git/repositories/{repo}/pullRequests/{id}/threads?api-version=7.0` |
| Create PR | `POST {org}/{project}/_apis/git/repositories/{repo}/pullrequests?api-version=7.1` |

All calls use header: `Authorization: Bearer <token>` + `Content-Type: application/json`
