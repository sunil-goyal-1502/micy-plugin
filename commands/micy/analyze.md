---
description: Analyze repository structure, architecture, and codebase patterns for onboarding and understanding
allowed-tools: Bash, Read, Glob, Grep, Task, AskUserQuestion
---

# Micy Repository Analysis

Perform a comprehensive analysis of a repository's structure, architecture, and patterns.

## Arguments
$ARGUMENTS

## Step 1: Determine Target

If arguments contain an ADO repo URL, parse the org/project/repo.
If empty, analyze the current workspace.

## Step 2: Gather Repository Information

### 2a: Basic Structure
```bash
# List top-level files and directories
ls -la
# or on Windows
dir /b

# Check for common config files
# package.json, tsconfig.json, .csproj, pom.xml, Cargo.toml, go.mod, etc.
```

### 2b: File Statistics
Use Glob to find files by type:
- `**/*.ts`, `**/*.js` (TypeScript/JavaScript)
- `**/*.cs` (C#)
- `**/*.py` (Python)
- `**/*.java` (Java)
- `**/*.go` (Go)

### 2c: Project Configuration
Read key config files:
- `package.json` / `*.csproj` / `pom.xml` / `go.mod`
- `README.md`
- `.gitignore`
- CI/CD configs (`.github/workflows/`, `azure-pipelines.yml`, `Jenkinsfile`)

### 2d: Dependencies
```bash
# For Node.js
cat package.json | jq '.dependencies, .devDependencies'
# For .NET
dotnet list package
# For Python
cat requirements.txt || cat Pipfile
```

## Step 3: Architecture Analysis

### 3a: Project Layout
Identify the architectural pattern:
- Monolith / Microservices / Monorepo
- MVC / MVVM / Clean Architecture / Hexagonal
- Frontend framework (React, Angular, Vue, etc.)
- Backend framework (Express, ASP.NET, Spring, etc.)

### 3b: Key Entry Points
Find main entry points:
- `src/index.ts`, `src/main.ts`, `Program.cs`, `main.py`, `main.go`
- API routes / controllers
- Service registrations

### 3c: Module Dependencies
Map out how modules depend on each other:
- Import/require patterns
- Service injection patterns
- API boundaries

### 3d: Testing Structure
- Test framework(s) used
- Test file locations
- Coverage configuration

## Step 4: Generate Architecture Diagram

Create a Mermaid diagram showing the high-level architecture:

```mermaid
graph TD
    A[Entry Point] --> B[Router/Controller]
    B --> C[Service Layer]
    C --> D[Data Access]
    D --> E[Database]
    B --> F[Middleware]
```

## Step 5: Present Analysis

```
# Repository Analysis: <repo_name>

## Overview
- **Language:** TypeScript/C#/Python/etc.
- **Framework:** Express/ASP.NET/Django/etc.
- **Architecture:** MVC/Clean/Microservice
- **Package Manager:** npm/NuGet/pip
- **Total Files:** N
- **Lines of Code:** ~N

## Project Structure
[Directory tree with descriptions]

## Architecture
[Mermaid diagram]

## Key Components
| Component | Path | Purpose |
|-----------|------|---------|
| API Layer | src/api/ | REST endpoints |
| Services | src/services/ | Business logic |
| Models | src/models/ | Data models |
| Tests | tests/ | Unit & integration tests |

## Dependencies
### Production
[key dependencies and their roles]

### Dev
[key dev dependencies]

## Configuration
- CI/CD: [type]
- Testing: [framework]
- Linting: [tools]

## Observations
1. [Notable patterns]
2. [Potential concerns]
3. [Recommendations]
```

## Step 6: Offer Next Actions

Ask the user:
1. Deep-dive into a specific component
2. Generate setup instructions
3. Create onboarding documentation
4. Identify technical debt
5. Review security posture
