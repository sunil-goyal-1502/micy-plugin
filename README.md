# Micy - AI Engineer for Claude Code

Multi-agent AI engineering assistant for code review, bug fixing, task planning, and Azure DevOps integration.

## Features

- **`/micy:review <PR-URL>`** - 4-pass parallel code review (Bugs, Security/SFI, DRY, Tests) for Azure DevOps PRs
- **`/micy:review-local`** - Review uncommitted local changes with the same 4-pass analysis
- **`/micy:bug <BUG-ID>`** - Analyze and fix an ADO bug with multi-agent workflow
- **`/micy:task <description>`** - Plan and execute complex engineering tasks
- **`/micy:analyze`** - Analyze repository structure and architecture
- **`/micy:address-review <PR-URL>`** - Triage and address existing PR review comments
- **`/micy:build-guidelines`** - Generate review guidelines from your team's PR history
- **`/micy:setup`** - Configure Azure DevOps connection

## Installation

### Option 1: Install from GitHub

```bash
# Add the marketplace
/plugin marketplace add <your-github-username>/micy-plugin

# Install the plugin
/plugin install micy
```

### Option 2: Install from local path

```bash
/plugin install /path/to/micy-plugin
```

## Setup

After installing, run the setup command:

```
/micy:setup
```

This will:
1. Authenticate with Azure DevOps via `az login` (Microsoft SSO)
2. Configure your ADO organization and project
3. Install helper scripts to `~/.micy/`
4. Test the connection

### Prerequisites

- **Azure CLI** (`az`): [Install guide](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli)
- **Python 3.6+**: Required for the data collector script
- **Claude Code**: v1.0.0 or later

## How It Works

### Code Review (`/micy:review`)

1. Fetches PR data from Azure DevOps REST API (details, iterations, changes, threads, file contents)
2. Optionally gathers deep local context (callers, interfaces, tests, neighboring patterns) if you have the repo cloned
3. Launches 4 specialized review agents **in parallel**:
   - **Bugs & Quality** - Logic errors, correctness, completeness, performance
   - **Security (SFI)** - Vulnerabilities mapped to Microsoft Secure Future Initiative pillars/principles
   - **DRY** - Duplicate code detection with complete refactoring solutions
   - **Tests** - Complete, runnable unit test suggestions
4. Combines all results into a single unified output with deduplication

### Review Output Format

Findings use text-based severity markers for terminal compatibility:
- `[CRITICAL]` - Must fix (bugs, security vulnerabilities, data loss)
- `[WARNING]` - Should fix (performance, edge cases, error handling)
- `[SUGGESTION]` - Could improve (code quality, DRY)
- `[TEST]` - Missing test coverage

## File Structure

```
micy-plugin/
├── .claude-plugin/
│   ├── plugin.json              # Plugin manifest
│   └── marketplace.json         # Marketplace definition
├── commands/micy/               # Slash commands
│   ├── review.md                # /micy:review - PR code review
│   ├── review-local.md          # /micy:review-local - Local changes review
│   ├── setup.md                 # /micy:setup - Configuration
│   ├── bug.md                   # /micy:bug - Bug analysis & fix
│   ├── task.md                  # /micy:task - Task execution
│   ├── analyze.md               # /micy:analyze - Repo analysis
│   ├── address-review.md        # /micy:address-review - Address PR comments
│   └── build-guidelines.md      # /micy:build-guidelines - Generate guidelines
├── agents/                      # Specialized review agents
│   ├── micy-orchestrator.md     # Main orchestration agent
│   ├── micy-bugs-quality-reviewer.md
│   ├── micy-security-reviewer.md
│   ├── micy-dry-analyzer.md
│   └── micy-test-generator.md
├── scripts/                     # Helper scripts
│   ├── pr_data_collector.py     # Single-script PR data gathering
│   ├── get-token.sh             # Token refresh (bash)
│   └── get-token.ps1            # Token refresh (PowerShell)
└── README.md
```

## Runtime Data

After setup, Micy stores runtime data in `~/.micy/`:

```
~/.micy/
├── config.json              # ADO connection config
├── scripts/
│   └── pr_data_collector.py # Installed data collector
├── memory_bank.md           # Session decisions & learnings
├── review-guidelines.md     # Team review guidelines (if built)
├── get-token.sh             # Token helper (bash)
└── get-token.ps1            # Token helper (PowerShell)
```

## Windows Compatibility

Micy is designed to work on Windows:
- Uses Python scripts instead of bash for-loops (avoids backslash escaping issues)
- Saves API responses to files instead of piping (avoids empty stdin on Windows)
- Uses `$HOME` and `Path.home()` for portable paths
- `az` CLI called with `shell=True` on Windows (it's a `.cmd` file)

## License

MIT
