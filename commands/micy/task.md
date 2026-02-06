---
description: Plan and execute a complex engineering task with multi-agent decomposition and orchestration
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, Task, WebFetch, AskUserQuestion
---

# Micy Task Execution (Multi-Agent)

Plan and execute a complex engineering task using multi-agent orchestration.

## Arguments
$ARGUMENTS

## Step 1: Parse Task Description

If no arguments provided, ask the user to describe their task.

The task description should include:
- What needs to be done
- Any constraints or requirements
- Relevant context (files, modules, etc.)

## Step 2: Initialize Memory Bank

Create or load `~/.micy/memory_bank.md`. Log the new task.

## Step 3: Task Decomposition

Act as a task decomposition expert. Break the task into 3-7 subtasks.

Available capabilities for subtasks:
- **analyze**: Analyze code, requirements, bugs, architecture
- **code**: Write or modify code
- **review**: Review code changes for quality
- **test**: Write or run tests
- **plan**: Create detailed plans
- **research**: Research docs, APIs, best practices

For each subtask:
```json
{
    "title": "Brief task title",
    "description": "What needs to be done",
    "capability": "analyze|code|review|test|plan|research",
    "priority": "high|medium|low"
}
```

Display the execution plan:

```
## Execution Plan

| # | Task | Capability | Priority |
|---|------|------------|----------|
| 1 | ... | analyze | high |
| 2 | ... | plan | high |
| 3 | ... | code | medium |
```

## Step 4: Execute Subtasks

Execute each subtask in order. For each subtask:

1. Show progress: `Step N/M: <title>`
2. Execute based on capability:
   - **analyze**: Read relevant files, search codebase, analyze patterns
   - **code**: Write/modify code using Edit/Write tools
   - **review**: Review the changes made so far
   - **test**: Write unit tests or run existing tests
   - **plan**: Create detailed implementation plans
   - **research**: Search docs, read files, explore codebase
3. Log the decision/result to memory bank
4. Present the output

If a subtask fails:
- Log the error
- Attempt to continue with the next subtask
- Note the failure in the summary

## Step 5: Compile Results

After all subtasks complete:

```
## Execution Summary

- **Total Steps:** N
- **Successful:** X
- **Failed:** Y

### Steps Completed
1. [Title] - Done
2. [Title] - Done
3. [Title] - Failed: [reason]

### Agent Memory Bank
#### Decisions Made
1. ...
#### Errors Encountered
1. ...
```

## Step 6: Offer Next Actions

Based on what was accomplished, offer:
1. Apply remaining changes
2. Run tests to validate
3. Create a PR with the changes
4. Review the changes for quality
5. Continue with follow-up tasks
