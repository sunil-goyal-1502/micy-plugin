#!/usr/bin/env python3
"""
Micy PR Data Collector - Fetches all PR data in a single execution.

Consolidates Steps 2a-2h of the review command into one script:
  - Config reading, token auth, PR API calls
  - File content fetching
  - Local repo detection and deep context gathering

Usage:
  python pr_data_collector.py <PR_URL> --scratchpad <DIR> [--local-repo-path <PATH>]

Output:
  Writes all data to <scratchpad>/ with a manifest.json summarizing everything.
"""

import argparse
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


def _elapsed(start):
    """Return elapsed seconds since start."""
    return f'{time.time() - start:.1f}s'


# ---------------------------------------------------------------------------
# URL Parsing
# ---------------------------------------------------------------------------

def parse_pr_url(url):
    """Parse ADO PR URL into org, project, repo, pr_id."""
    # https://{org}.visualstudio.com/{project}/_git/{repo}/pullrequest/{id}
    m = re.match(
        r'https://([^/]+\.visualstudio\.com)/([^/]+)/_git/([^/]+)/pullrequest/(\d+)',
        url, re.IGNORECASE,
    )
    if m:
        return {
            'org': f'https://{m.group(1)}',
            'project': m.group(2),
            'repo': m.group(3),
            'pr_id': m.group(4),
        }
    # https://dev.azure.com/{org}/{project}/_git/{repo}/pullrequest/{id}
    m = re.match(
        r'https://dev\.azure\.com/([^/]+)/([^/]+)/_git/([^/]+)/pullrequest/(\d+)',
        url, re.IGNORECASE,
    )
    if m:
        return {
            'org': f'https://dev.azure.com/{m.group(1)}',
            'project': m.group(2),
            'repo': m.group(3),
            'pr_id': m.group(4),
        }
    return None


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

ADO_RESOURCE = '499b84ac-1321-427f-aa17-267ca6975798'


def get_token():
    """Get Bearer token via az CLI."""
    # On Windows, az is a .cmd file - need shell=True
    use_shell = sys.platform == 'win32'
    try:
        cmd = 'az account get-access-token --resource {} --query accessToken -o tsv'.format(ADO_RESOURCE)
        result = subprocess.run(
            cmd, shell=True,
            capture_output=True, text=True, timeout=30,
        )
        token = result.stdout.strip()
        if not token:
            print(f'ERROR: az CLI returned empty token. stderr: {result.stderr.strip()}')
            sys.exit(1)
        return token
    except FileNotFoundError:
        print('ERROR: az CLI not found. Run "az login" first.')
        sys.exit(1)
    except subprocess.TimeoutExpired:
        print('ERROR: az CLI timed out.')
        sys.exit(1)


# ---------------------------------------------------------------------------
# API Helpers
# ---------------------------------------------------------------------------

CTX = ssl.create_default_context()


def api_get(url, token, timeout=30):
    """GET request to ADO API, returns parsed JSON."""
    req = urllib.request.Request(url, headers={
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
    })
    resp = urllib.request.urlopen(req, context=CTX, timeout=timeout)
    return json.loads(resp.read().decode('utf-8'))


def api_get_text(url, token, timeout=15):
    """GET request returning raw text (for file contents)."""
    req = urllib.request.Request(url, headers={
        'Authorization': f'Bearer {token}',
    })
    resp = urllib.request.urlopen(req, context=CTX, timeout=timeout)
    return resp.read()


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def read_config():
    """Read ~/.micy/config.json."""
    config_path = Path.home() / '.micy' / 'config.json'
    if not config_path.exists():
        print(f'ERROR: Config not found at {config_path}. Run /micy:setup first.')
        sys.exit(1)
    with open(config_path) as f:
        return json.load(f)


def ensure_memory_bank():
    """Check for ~/.micy/memory_bank.md and create it if missing."""
    from datetime import date
    mb_path = Path.home() / '.micy' / 'memory_bank.md'
    if mb_path.exists():
        print(f'[mem] Memory bank exists: {mb_path}')
        return str(mb_path)

    mb_path.parent.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    content = f"""# Micy Agent Memory Bank

> **Session Started**: {today}
> **Workspace**: {Path.home()}

## Decision Log
| Time | Agent | Action | Details |
|------|-------|--------|---------|

## Error Log
| Time | Agent | Error | Severity |
|------|-------|-------|----------|

## Learnings
"""
    with open(mb_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f'[mem] Created memory bank: {mb_path}')
    return str(mb_path)


# ---------------------------------------------------------------------------
# PR Metadata Fetching (Steps 2c-2e)
# ---------------------------------------------------------------------------

def fetch_pr_metadata(org, project, repo, pr_id, token, scratchpad):
    """Fetch PR metadata from API (details, iterations, changes, threads). No file contents."""
    base = f'{org}/{project}/_apis/git/repositories/{repo}'
    results = {}

    # Step 2c: PR Details
    print('[2c] Fetching PR details...')
    pr_details = api_get(f'{base}/pullRequests/{pr_id}?api-version=7.1', token)
    with open(os.path.join(scratchpad, 'pr_details.json'), 'w', encoding='utf-8') as f:
        json.dump(pr_details, f, indent=2)
    results['status'] = pr_details.get('status', 'unknown')
    results['title'] = pr_details.get('title', '')
    results['author'] = pr_details.get('createdBy', {}).get('displayName', '')
    results['source_branch'] = pr_details.get('sourceRefName', '').replace('refs/heads/', '')
    results['target_branch'] = pr_details.get('targetRefName', '').replace('refs/heads/', '')
    results['source_commit'] = pr_details.get('lastMergeSourceCommit', {}).get('commitId', '')
    results['is_draft'] = pr_details.get('isDraft', False)
    results['description'] = pr_details.get('description', '')

    reviewers = []
    for r in pr_details.get('reviewers', []):
        name = r.get('displayName', '')
        vote = r.get('vote', 0)
        vote_text = {10: 'approved', 5: 'approved-suggestions', 0: 'no-vote', -5: 'waiting', -10: 'rejected'}.get(vote, str(vote))
        reviewers.append({'name': name, 'vote': vote_text, 'isContainer': r.get('isContainer', False)})
    results['reviewers'] = reviewers
    print(f'  Status: {results["status"]}, Author: {results["author"]}')

    # Step 2d: Iterations and Changes
    print('[2d] Fetching iterations...')
    iterations = api_get(f'{base}/pullRequests/{pr_id}/iterations?api-version=7.1', token)
    with open(os.path.join(scratchpad, 'pr_iterations.json'), 'w', encoding='utf-8') as f:
        json.dump(iterations, f, indent=2)
    iter_list = iterations.get('value', [])
    last_iter_id = iter_list[-1]['id'] if iter_list else 1
    results['iteration_count'] = len(iter_list)
    print(f'  Iterations: {len(iter_list)}, using last: {last_iter_id}')

    print(f'[2d] Fetching changes for iteration {last_iter_id}...')
    changes = api_get(f'{base}/pullRequests/{pr_id}/iterations/{last_iter_id}/changes?api-version=7.1', token)
    with open(os.path.join(scratchpad, 'pr_changes.json'), 'w', encoding='utf-8') as f:
        json.dump(changes, f, indent=2)
    changed_files = []
    for entry in changes.get('changeEntries', []):
        item = entry.get('item', {})
        path = item.get('path', '')
        ct = entry.get('changeType', '')
        if path:
            changed_files.append({'path': path, 'changeType': ct})
    results['changed_files'] = changed_files
    print(f'  Changed files: {len(changed_files)}')

    # Step 2e: Threads
    print('[2e] Fetching review threads...')
    threads = api_get(f'{base}/pullRequests/{pr_id}/threads?api-version=7.1', token)
    with open(os.path.join(scratchpad, 'pr_threads.json'), 'w', encoding='utf-8') as f:
        json.dump(threads, f, indent=2)
    human_comments = []
    for t in threads.get('value', []):
        if t.get('isDeleted'):
            continue
        comments = t.get('comments', [])
        if comments and comments[0].get('commentType') == 'system':
            continue
        for c in comments:
            if c.get('commentType') != 'system':
                human_comments.append({
                    'author': c.get('author', {}).get('displayName', ''),
                    'content': (c.get('content', '') or '')[:500],
                    'file': t.get('threadContext', {}).get('filePath', '') if t.get('threadContext') else '',
                })
    results['human_comment_count'] = len(human_comments)
    print(f'  Human comments: {len(human_comments)}')

    return results


# ---------------------------------------------------------------------------
# File Content Fetching (Step 2f)
# ---------------------------------------------------------------------------

SKIP_EXTENSIONS = ('.json', '.xml', '.config', '.csproj', '.sln', '.props', '.targets')


def _should_skip_file(fpath):
    """Check if a file should be skipped from content fetching."""
    if fpath.endswith(SKIP_EXTENSIONS):
        if 'appsettings' not in fpath.lower():
            return True
    return False


def fetch_files_via_api(org, project, repo, results, token, scratchpad):
    """Fetch file contents from ADO API (fallback when no local repo)."""
    print('[2f] Fetching file contents from API...')
    is_completed = results['status'] == 'completed'
    version_type = 'commit' if is_completed else 'branch'
    version = results['source_commit'] if is_completed else results['source_branch']
    if is_completed and not version:
        print('  WARNING: No source commit found for completed PR')

    items_base = f'{org}/{project}/_apis/git/repositories/{repo}/items'
    files_dir = os.path.join(scratchpad, 'pr_files')
    os.makedirs(files_dir, exist_ok=True)
    fetched_files = []
    skipped_files = []

    for cf in results.get('changed_files', []):
        fpath = cf['path']
        if _should_skip_file(fpath):
            skipped_files.append(fpath)
            continue

        safe_name = fpath.replace('/', '_').lstrip('_') + '.txt'
        encoded_path = urllib.parse.quote(fpath, safe='/')
        url = f'{items_base}?path={encoded_path}&versionDescriptor.versionType={version_type}&versionDescriptor.version={version}&api-version=7.1&$format=text'

        try:
            content = api_get_text(url, token)
            out_path = os.path.join(files_dir, safe_name)
            with open(out_path, 'wb') as f:
                f.write(content)
            fetched_files.append({'path': fpath, 'local_file': safe_name, 'size': len(content)})
            print(f'  OK {len(content):>6} bytes: {fpath.split("/")[-1]}')
        except Exception as e:
            print(f'  FAIL: {fpath.split("/")[-1]} - {e}')
            skipped_files.append(fpath)

    return fetched_files, skipped_files


def fetch_files_from_local_repo(repo_path, source_commit, changed_files, scratchpad, source_branch=None):
    """Read file contents from local git repo using git show.

    Returns (fetched_files, skipped_files) or None if source commit is unavailable.
    """
    t0 = time.time()
    print('[2f] Reading file contents from local repo...')
    files_dir = os.path.join(scratchpad, 'pr_files')
    os.makedirs(files_dir, exist_ok=True)
    fetched_files = []
    skipped_files = []

    # Smart fetch: check if commit exists locally BEFORE fetching
    commit_available = False
    if source_commit:
        result = subprocess.run(
            ['git', '-C', repo_path, 'cat-file', '-t', source_commit],
            capture_output=True, text=True, timeout=5,
        )
        commit_available = result.returncode == 0

    if commit_available:
        print(f'  Source commit {source_commit[:8]} found locally, skipping fetch ({_elapsed(t0)})')
    elif source_commit:
        # Try targeted fetch of just the source branch (much faster than full fetch)
        if source_branch:
            print(f'  Fetching branch origin/{source_branch}...')
            subprocess.run(
                ['git', '-C', repo_path, 'fetch', 'origin', source_branch, '--quiet'],
                capture_output=True, timeout=60,
            )
        else:
            # Last resort: fetch all (slow on large repos)
            print('  Fetching origin (full)...')
            subprocess.run(
                ['git', '-C', repo_path, 'fetch', 'origin', '--quiet'],
                capture_output=True, timeout=120,
            )

        # Verify commit is now available
        result = subprocess.run(
            ['git', '-C', repo_path, 'cat-file', '-t', source_commit],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode != 0:
            print(f'  WARNING: Source commit {source_commit[:8]} not found after fetch, falling back to API ({_elapsed(t0)})')
            return None  # Signal caller to fall back to API
        print(f'  Commit available after targeted fetch ({_elapsed(t0)})')

    for cf in changed_files:
        fpath = cf['path']
        if _should_skip_file(fpath):
            skipped_files.append(fpath)
            continue

        safe_name = fpath.replace('/', '_').lstrip('_') + '.txt'
        git_path = fpath.lstrip('/')  # git show expects no leading /

        try:
            if source_commit:
                # Read file at the exact PR source commit
                result = subprocess.run(
                    ['git', '-C', repo_path, 'show', f'{source_commit}:{git_path}'],
                    capture_output=True, timeout=10,
                )
                if result.returncode == 0:
                    content = result.stdout
                else:
                    # File may have been deleted in this commit - try working tree
                    full_path = os.path.join(repo_path, git_path)
                    if os.path.exists(full_path):
                        with open(full_path, 'rb') as f:
                            content = f.read()
                    else:
                        skipped_files.append(fpath)
                        continue
            else:
                # No source commit - read from working tree
                full_path = os.path.join(repo_path, git_path)
                if os.path.exists(full_path):
                    with open(full_path, 'rb') as f:
                        content = f.read()
                else:
                    skipped_files.append(fpath)
                    continue

            out_path = os.path.join(files_dir, safe_name)
            with open(out_path, 'wb') as f:
                f.write(content)
            fetched_files.append({'path': fpath, 'local_file': safe_name, 'size': len(content)})
            print(f'  OK {len(content):>6} bytes: {fpath.split("/")[-1]}')
        except Exception as e:
            print(f'  FAIL: {fpath.split("/")[-1]} - {e}')
            skipped_files.append(fpath)

    return fetched_files, skipped_files


# ---------------------------------------------------------------------------
# Local Repo Detection (Step 2g)
# ---------------------------------------------------------------------------

REPO_PATTERNS = [
    r'dev\.azure\.com/[^/]+/[^/]+/_git/([^\s\.]+)',
    r'visualstudio\.com/[^/]+/_git/([^\s\.]+)',
    r'ssh\.dev\.azure\.com:v3/[^/]+/[^/]+/([^\s\.]+)',
    r'vs-ssh\.visualstudio\.com:v3/[^/]+/[^/]+/([^\s\.]+)',
]


def check_repo_match(repo_path, pr_repo_name):
    """Check if repo at repo_path matches the PR's repo name."""
    try:
        result = subprocess.run(
            ['git', '-C', repo_path, 'rev-parse', '--is-inside-work-tree'],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode != 0:
            return False

        result = subprocess.run(
            ['git', '-C', repo_path, 'remote', '-v'],
            capture_output=True, text=True, timeout=5,
        )
        for line in result.stdout.strip().split('\n'):
            for pattern in REPO_PATTERNS:
                m = re.search(pattern, line, re.IGNORECASE)
                if m:
                    local_repo = urllib.parse.unquote(m.group(1)).rstrip('/').lower()
                    if local_repo == pr_repo_name.lower():
                        return True
        return False
    except Exception:
        return False


def detect_local_repo(pr_repo_name, explicit_path=None):
    """Detect if we're in or can find the matching repo."""
    # If explicit path provided, validate it
    if explicit_path:
        if check_repo_match(explicit_path, pr_repo_name):
            return explicit_path
        print(f'  WARNING: Provided path does not match repo "{pr_repo_name}"')
        return None

    # Check CWD
    cwd = os.getcwd()
    if check_repo_match(cwd, pr_repo_name):
        # Get repo root
        result = subprocess.run(
            ['git', 'rev-parse', '--show-toplevel'],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()

    return None


# ---------------------------------------------------------------------------
# Deep Local Context (Step 2h)
# ---------------------------------------------------------------------------

def git_cmd(repo_path, *args, timeout=30):
    """Run a git command and return stdout."""
    try:
        result = subprocess.run(
            ['git', '-C', repo_path] + list(args),
            capture_output=True, text=True, timeout=timeout,
        )
        return result.stdout.strip(), result.returncode
    except Exception:
        return '', 1


def _get_search_paths(changed_files):
    """Extract scoped search directories from PR changed file paths.

    Strategy: go up to the project-level directory (2nd path component under src/ or test/)
    so we catch callers across the same project without searching the entire repo.
    Example: /src/Microsoft.OutlookService.Copilot.EmailPersonalization/Services/Foo.cs
             -> src/Microsoft.OutlookService.Copilot.EmailPersonalization
    Falls back to the immediate parent dir if path is shallow.
    """
    search_dirs = set()
    for cf in changed_files:
        parts = cf['path'].strip('/').split('/')
        # Find the project-level directory: src/{ProjectName} or test/{ProjectName}
        if len(parts) >= 2 and parts[0].lower() in ('src', 'test'):
            # Use first two components: src/ProjectName or test/ProjectName
            search_dirs.add('/'.join(parts[:2]))
        elif len(parts) >= 2:
            # Not under src/ or test/ -- use parent dir
            search_dirs.add('/'.join(parts[:-1]))
        # else: root-level file, will be covered by other paths or skipped

    return sorted(search_dirs) if search_dirs else []


def gather_deep_context(repo_path, changed_files, target_branch, source_commit, scratchpad):
    """Gather deep local context from the repo. Returns context dict."""
    t0 = time.time()
    context = {
        'repo_path': repo_path,
        'repo_state': {},
        'callers': [],
        'interfaces': [],
        'test_files': [],
        'neighbors': [],
    }

    # 2h-i: Check repo state
    print('[2h-i] Checking repo state...')
    status_out, _ = git_cmd(repo_path, 'status', '--porcelain')
    branch_out, _ = git_cmd(repo_path, 'branch', '--show-current')
    context['repo_state'] = {
        'current_branch': branch_out,
        'is_dirty': bool(status_out.strip()),
        'dirty_files': status_out.strip().split('\n')[:5] if status_out.strip() else [],
    }
    print(f'  Branch: {branch_out}, Dirty: {context["repo_state"]["is_dirty"]}')

    # 2h-ii: Get diff stat only (full diff is expensive and not used by review agents)
    print('[2h-ii] Getting diff stat...')
    if source_commit:
        diff_stat, rc = git_cmd(repo_path, 'diff', f'origin/{target_branch}...{source_commit}', '--stat')
        if rc == 0:
            context['diff_stat'] = diff_stat
            print(f'  Diff stat retrieved ({_elapsed(t0)})')
        else:
            print(f'  Diff stat failed (rc={rc})')

    # 2h-iii: Gather callers and usages (PARALLELIZED, SCOPED to PR directories)
    t_grep = time.time()
    print('[2h-iii] Gathering callers (parallel, scoped)...')
    src_files = [f['path'] for f in changed_files if '/test/' not in f['path'].lower() and f['path'].endswith(('.cs', '.ts', '.js', '.py', '.go', '.java'))]
    symbols = extract_symbols(repo_path, src_files)

    # Scope grep to only the project directories touched by this PR
    search_paths = _get_search_paths(changed_files)
    if search_paths:
        print(f'  Search scope: {", ".join(search_paths)}')

    # Run all git grep calls in parallel, scoped to PR directories
    grep_results = {}
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {}
        for sym in symbols:
            # git grep -n --max-count=5 -w <symbol> -- <path1> <path2> ...
            cmd_args = ['grep', '-n', '--max-count=5', '-w', sym]
            if search_paths:
                cmd_args.append('--')
                cmd_args.extend(search_paths)
            futures[executor.submit(git_cmd, repo_path, *cmd_args)] = sym
        for future in as_completed(futures):
            sym = futures[future]
            grep_results[sym] = future.result()

    # Process results (respecting max_total cap)
    total_callers = 0
    max_total = 15
    for symbol in symbols:  # iterate in original order
        if total_callers >= max_total:
            break
        grep_out, rc = grep_results.get(symbol, ('', 1))
        if rc == 0 and grep_out:
            matches = []
            for line in grep_out.split('\n')[:5]:
                if total_callers >= max_total:
                    break
                parts = line.split(':', 2)
                if len(parts) >= 3:
                    match_file = parts[0]
                    match_line = parts[1]
                    match_content = parts[2].strip()
                    is_changed = any(match_file.replace('\\', '/').endswith(cf['path'].lstrip('/')) for cf in changed_files)
                    if not is_changed:
                        matches.append({
                            'file': match_file,
                            'line': match_line,
                            'content': match_content[:200],
                        })
                        total_callers += 1
            if matches:
                context['callers'].append({'symbol': symbol, 'usages': matches})

    print(f'  Found {total_callers} caller locations for {len(context["callers"])} symbols ({_elapsed(t_grep)})')

    # 2h-iv: Gather interface/base class definitions
    print('[2h-iv] Gathering interfaces...')
    total_ifaces = 0
    max_ifaces = 8
    for cf in changed_files:
        if total_ifaces >= max_ifaces:
            break
        if not cf['path'].endswith('.cs'):
            continue
        full_path = os.path.join(repo_path, cf['path'].lstrip('/'))
        if not os.path.exists(full_path):
            continue
        try:
            with open(full_path, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read()
            # Find : IInterface or : BaseClass patterns
            for m in re.finditer(r'class\s+\w+\s*:\s*([^{\n]+)', content):
                if total_ifaces >= max_ifaces:
                    break
                bases = [b.strip() for b in m.group(1).split(',')]
                for base in bases[:3]:
                    base_name = base.split('<')[0].strip()  # Remove generics
                    if not base_name or base_name in ('object', 'System.Object'):
                        continue
                    # Search for definition (scoped to PR directories)
                    iface_cmd = ['grep', '-rn', '-E', f'(interface|class|abstract class)\\s+{base_name}', '--max-count=2']
                    if search_paths:
                        iface_cmd.append('--')
                        iface_cmd.extend(search_paths)
                    grep_out, rc = git_cmd(repo_path, *iface_cmd)
                    if rc == 0 and grep_out:
                        for line in grep_out.split('\n')[:1]:
                            parts = line.split(':', 2)
                            if len(parts) >= 3:
                                iface_file = parts[0]
                                iface_line = parts[1]
                                # Read a snippet around the definition
                                try:
                                    with open(os.path.join(repo_path, iface_file), 'r', encoding='utf-8', errors='replace') as ff:
                                        lines = ff.readlines()
                                    start = max(0, int(iface_line) - 1)
                                    end = min(len(lines), start + 40)
                                    snippet = ''.join(lines[start:end])
                                    context['interfaces'].append({
                                        'name': base_name,
                                        'file': iface_file,
                                        'line': iface_line,
                                        'snippet': snippet[:2000],
                                    })
                                    total_ifaces += 1
                                except Exception:
                                    pass
        except Exception:
            pass

    print(f'  Found {total_ifaces} interface/base class definitions')

    # 2h-v: Find related test files
    print('[2h-v] Finding related test files...')
    total_tests = 0
    max_tests = 8
    for cf in changed_files:
        if total_tests >= max_tests:
            break
        if '/test/' in cf['path'].lower():
            continue  # Skip test files themselves
        basename = cf['path'].split('/')[-1].replace('.cs', '').replace('.ts', '').replace('.js', '').replace('.py', '')
        # Search for test files
        for pattern in [f'{basename}Tests.cs', f'{basename}Test.cs', f'{basename}.test.ts', f'{basename}.spec.ts', f'test_{basename}.py']:
            if total_tests >= max_tests:
                break
            grep_out, rc = git_cmd(repo_path, 'ls-files', f'*{pattern}')
            if rc == 0 and grep_out:
                for test_file in grep_out.split('\n')[:2]:
                    if total_tests >= max_tests:
                        break
                    test_file = test_file.strip()
                    if not test_file:
                        continue
                    full_test = os.path.join(repo_path, test_file)
                    if os.path.exists(full_test):
                        try:
                            with open(full_test, 'r', encoding='utf-8', errors='replace') as f:
                                lines = f.readlines()[:100]
                            context['test_files'].append({
                                'for_file': cf['path'],
                                'test_file': test_file,
                                'preview': ''.join(lines)[:3000],
                            })
                            total_tests += 1
                        except Exception:
                            pass

    print(f'  Found {total_tests} related test files')

    # 2h-vi: Read neighboring files
    print('[2h-vi] Reading neighboring files...')
    total_neighbors = 0
    max_neighbors = 6
    seen_dirs = set()

    for cf in changed_files:
        if total_neighbors >= max_neighbors:
            break
        dir_path = '/'.join(cf['path'].split('/')[:-1])
        if dir_path in seen_dirs:
            continue
        seen_dirs.add(dir_path)

        full_dir = os.path.join(repo_path, dir_path.lstrip('/'))
        if not os.path.isdir(full_dir):
            continue

        changed_basenames = {f['path'].split('/')[-1] for f in changed_files}
        neighbors_found = 0

        try:
            entries = sorted(os.listdir(full_dir))
            for entry in entries:
                if neighbors_found >= 2 or total_neighbors >= max_neighbors:
                    break
                if entry in changed_basenames:
                    continue
                if not entry.endswith(('.cs', '.ts', '.js', '.py', '.go', '.java')):
                    continue
                if entry.endswith(('.json', '.xml', '.config')):
                    continue

                full_file = os.path.join(full_dir, entry)
                if os.path.isfile(full_file):
                    try:
                        with open(full_file, 'r', encoding='utf-8', errors='replace') as f:
                            lines = f.readlines()[:80]
                        context['neighbors'].append({
                            'file': f'{dir_path}/{entry}',
                            'preview': ''.join(lines)[:3000],
                        })
                        neighbors_found += 1
                        total_neighbors += 1
                    except Exception:
                        pass
        except Exception:
            pass

    print(f'  Found {total_neighbors} neighboring files')

    return context


def extract_symbols(repo_path, src_files):
    """Extract public method/class names from changed source files."""
    symbols = set()
    skip_names = {'ToString', 'Dispose', 'GetHashCode', 'Equals', 'get', 'set',
                  'Main', 'Configure', 'ConfigureServices'}

    for fpath in src_files:
        full_path = os.path.join(repo_path, fpath.lstrip('/'))
        if not os.path.exists(full_path):
            continue
        try:
            with open(full_path, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read()
            # C# public methods
            for m in re.finditer(r'public\s+(?:static\s+)?(?:async\s+)?(?:override\s+)?(?:virtual\s+)?[\w<>\[\],\s]+?\s+(\w+)\s*[\(<]', content):
                name = m.group(1)
                if name not in skip_names and len(name) > 3 and not name[0].islower():
                    symbols.add(name)
            # C# class names
            for m in re.finditer(r'(?:public|internal)\s+(?:sealed\s+)?(?:abstract\s+)?(?:partial\s+)?class\s+(\w+)', content):
                name = m.group(1)
                if name not in skip_names:
                    symbols.add(name)
            # C# interface names
            for m in re.finditer(r'(?:public|internal)\s+interface\s+(\w+)', content):
                symbols.add(m.group(1))
        except Exception:
            pass

    return list(symbols)[:20]  # Cap at 20 symbols


# ---------------------------------------------------------------------------
# Compile Context Summary (Step 2h-vii)
# ---------------------------------------------------------------------------

def compile_context_summary(context, scratchpad):
    """Compile local context into a markdown summary file."""
    lines = []
    lines.append('## Local Codebase Context\n')
    lines.append('> This PR\'s repository matches the local checkout. The following context was gathered')
    lines.append('> from the local codebase to supplement the PR\'s changed files.\n')

    # Callers
    if context.get('callers'):
        lines.append('### Callers and Usages\n')
        for caller in context['callers']:
            lines.append(f'**`{caller["symbol"]}`**:')
            for u in caller['usages']:
                lines.append(f'- `{u["file"]}:{u["line"]}`: `{u["content"]}`')
            lines.append('')

    # Interfaces
    if context.get('interfaces'):
        lines.append('### Interface and Base Class Definitions\n')
        for iface in context['interfaces']:
            lines.append(f'**`{iface["name"]}`** (defined in `{iface["file"]}:{iface["line"]}`):')
            lines.append(f'```csharp\n{iface["snippet"]}\n```\n')

    # Test files
    if context.get('test_files'):
        lines.append('### Related Test Files\n')
        for tf in context['test_files']:
            lines.append(f'**Existing tests for `{tf["for_file"]}`:**')
            lines.append(f'- `{tf["test_file"]}`')
            lines.append(f'```\n{tf["preview"][:2000]}\n```\n')

    # Neighbors
    if context.get('neighbors'):
        lines.append('### Neighboring Patterns\n')
        for n in context['neighbors']:
            lines.append(f'**`{n["file"]}`**:')
            lines.append(f'```\n{n["preview"][:2000]}\n```\n')

    summary = '\n'.join(lines)

    # Cap at ~50KB
    if len(summary) > 50000:
        summary = summary[:50000] + '\n\n... (truncated to 50KB limit)\n'

    summary_path = os.path.join(scratchpad, 'local_context_summary.md')
    with open(summary_path, 'w', encoding='utf-8') as f:
        f.write(summary)

    return summary_path


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description='Micy PR Data Collector')
    parser.add_argument('pr_url', help='Azure DevOps PR URL')
    parser.add_argument('--scratchpad', required=True, help='Scratchpad directory for output')
    parser.add_argument('--local-repo-path', default=None, help='Path to local repo checkout')
    args = parser.parse_args()

    os.makedirs(args.scratchpad, exist_ok=True)

    # Step 1: Parse URL
    t_start = time.time()
    print('=' * 60)
    print('MICY PR DATA COLLECTOR')
    print('=' * 60)
    parsed = parse_pr_url(args.pr_url)
    if not parsed:
        print(f'ERROR: Could not parse PR URL: {args.pr_url}')
        sys.exit(1)
    print(f'[1] Parsed: org={parsed["org"]}, project={parsed["project"]}, repo={parsed["repo"]}, PR={parsed["pr_id"]}')

    # Step 2a: Read config (for reference, URL overrides)
    print('[2a] Reading config...')
    config = read_config()
    print(f'  Config org: {config.get("organization", "?")}')

    # Step 2b: Get token
    t_token = time.time()
    print('[2b] Getting Bearer token...')
    token = get_token()
    print(f'  Token length: {len(token)} ({_elapsed(t_token)})')

    # Steps 2c-2e: Fetch PR metadata (details, iterations, changes, threads)
    t_api = time.time()
    results = fetch_pr_metadata(parsed['org'], parsed['project'], parsed['repo'], parsed['pr_id'], token, args.scratchpad)
    print(f'  API metadata complete ({_elapsed(t_api)})')

    # Step 2g: Detect local repo BEFORE file fetching (optimization)
    print('[2g] Detecting local repository match...')
    local_repo_path = detect_local_repo(parsed['repo'], args.local_repo_path)

    # Step 2f: Fetch file contents (from local repo or API)
    if local_repo_path:
        print(f'  LOCAL_MATCH=true at {local_repo_path}')
        results['local_match'] = True
        results['local_repo_path'] = local_repo_path
        results['local_match_source'] = 'user-provided' if args.local_repo_path else 'auto-detect'

        # Try reading files from local git repo (much faster than API)
        t_files = time.time()
        local_result = fetch_files_from_local_repo(
            local_repo_path, results['source_commit'],
            results['changed_files'], args.scratchpad,
            source_branch=results['source_branch'],
        )
        if local_result is not None:
            fetched_files, skipped_files = local_result
            results['fetched_files'] = fetched_files
            results['skipped_files'] = skipped_files
            results['file_source'] = 'local'
            print(f'  Local file read complete ({_elapsed(t_files)})')
        else:
            # Fallback to API if source commit not available locally
            print('[2f] Falling back to API for file contents...')
            fetched_files, skipped_files = fetch_files_via_api(
                parsed['org'], parsed['project'], parsed['repo'],
                results, token, args.scratchpad,
            )
            results['fetched_files'] = fetched_files
            results['skipped_files'] = skipped_files
            results['file_source'] = 'api-fallback'

        # Step 2h: Gather deep local context
        t_ctx = time.time()
        print('[2h] Gathering deep local context...')
        context = gather_deep_context(
            local_repo_path,
            results['changed_files'],
            results['target_branch'],
            results['source_commit'],
            args.scratchpad,
        )
        print(f'  Deep context complete ({_elapsed(t_ctx)})')
        results['local_context'] = {
            'callers_count': sum(len(c['usages']) for c in context.get('callers', [])),
            'interfaces_count': len(context.get('interfaces', [])),
            'test_files_count': len(context.get('test_files', [])),
            'neighbors_count': len(context.get('neighbors', [])),
        }

        # 2h-vii: Compile context summary
        summary_path = compile_context_summary(context, args.scratchpad)
        results['local_context_summary_file'] = os.path.basename(summary_path)
        print(f'  Context summary written to {summary_path}')
    else:
        print('  LOCAL_MATCH=false')
        results['local_match'] = False
        results['local_repo_path'] = None
        results['local_match_source'] = 'skipped' if not args.local_repo_path else 'no-match'

        # Fetch files from API (no local repo available)
        fetched_files, skipped_files = fetch_files_via_api(
            parsed['org'], parsed['project'], parsed['repo'],
            results, token, args.scratchpad,
        )
        results['fetched_files'] = fetched_files
        results['skipped_files'] = skipped_files
        results['file_source'] = 'api'

    # Ensure memory bank exists
    print('[mem] Checking memory bank...')
    mb_path = ensure_memory_bank()
    results['memory_bank_path'] = mb_path

    # Write manifest
    manifest_path = os.path.join(args.scratchpad, 'manifest.json')
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2)

    print('')
    print('=' * 60)
    print('DATA COLLECTION COMPLETE')
    print('=' * 60)
    print(f'  Manifest: {manifest_path}')
    print(f'  Files fetched: {len(results["fetched_files"])} (source: {results.get("file_source", "unknown")})')
    print(f'  Local match: {results["local_match"]}')
    if results['local_match']:
        lc = results.get('local_context', {})
        print(f'  Callers: {lc.get("callers_count", 0)}, Interfaces: {lc.get("interfaces_count", 0)}, Tests: {lc.get("test_files_count", 0)}, Neighbors: {lc.get("neighbors_count", 0)}')
    print(f'  Status: {results["status"]}, Author: {results["author"]}')


if __name__ == '__main__':
    main()
