#!/usr/bin/env python3

# Copyright 2024 - 2025 Khalil Estell and the libhal contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
libhal API Documentation Builder

This script handles the building and deployment of API documentation for libhal
repositories. It can run locally or in CI environments, and performs the following:

1. Checks for required dependencies (doxygen, sphinx)
2. Builds documentation for the current repository
3. Optionally creates a PR to an `api` repository with the generated docs

Usage:
    python3 api.py build --version 1.2.3
    python3 api.py deploy --version 1.2.3 --repo-name libhal-arm-mcu
"""

from packaging import version
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
import re
import requests
try:
    from git import Repo, GitCommandError
    HAS_GITPYTHON = True
except ImportError:
    HAS_GITPYTHON = False


def sort_versions_and_branches(items):
    """
    Sort a mixed list of semantic versions and branch names.
    Branches appear at the top, followed by semantic versions in descending order.

    Args:
        items: List of strings containing branch names and semantic versions

    Returns:
        Sorted list with branches at the top followed by semantic versions
    """
    branches = []
    versions = []

    # Regex pattern to identify semantic versions (matches patterns like
    # '1.2.3', '1.2.3', etc.)
    semver_pattern = re.compile(r'^(\d+(\.\d+)*)(-.*)?$')

    for item in items:
        if semver_pattern.match(item):
            versions.append(item)
        else:
            branches.append(item)

    # Sort branches alphabetically
    branches.sort()

    # Sort versions using packaging.version for proper semantic versioning rules
    # Convert version strings to Version objects for comparison
    versions.sort(key=lambda x: version.parse(x))

    # Combine with branches first, then versions
    return branches + versions


def docs_folder(full_version: str) -> str:
    """
    Get the name of the folder that holds a version's docs.

    Patches of a release share one folder, so 4.23.0 and 4.23.2 both go to
    4.23. Prereleases and branches, such as 5.0.0-alpha.37 and main, get a
    folder of their own name.

    Args:
        full_version: The version or branch, such as 4.23.2

    Returns:
        str: The folder name, such as 4.23
    """
    try:
        parsed = version.parse(full_version)
    except version.InvalidVersion:
        return full_version
    if parsed.is_prerelease:
        return full_version
    return f"{parsed.major}.{parsed.minor}"


def read_published_versions(repo_dir: str) -> dict:
    """
    Read which version each docs folder holds from switcher.json.

    Args:
        repo_dir: Path to the library's directory in the API repo

    Returns:
        dict: Version by folder name, such as {"4.23": "4.23.2"}
    """
    switcher_path = os.path.join(repo_dir, "switcher.json")
    published = {}
    if not os.path.exists(switcher_path):
        return published
    with open(switcher_path) as f:
        entries = json.load(f)
    for entry in entries:
        folder = entry["url"].rstrip("/").split("/")[-1]
        published[folder] = entry["version"]
    return published


def is_older_patch(new_version: str, published_version: str) -> bool:
    """
    Check if new_version is an older release than the one already published.

    Args:
        new_version: The version being deployed
        published_version: The version its folder holds, or None if it's new

    Returns:
        bool: True if deploying new_version would replace newer docs
    """
    if published_version is None:
        return False
    try:
        return version.parse(new_version) < version.parse(published_version)
    except version.InvalidVersion:
        # Branches such as main have no order
        return False


def generate_switcher_json(repo_dir: str,
                           repo_name: str,
                           published: dict,
                           organization: str = "libhal") -> bool:
    """
    Generate the switcher.json file by scanning the repository directory.

    Each entry gives the full version, which the docs pages match to mark the
    current one in the version menu, and the URL of the folder that holds it.

    Args:
        repo_dir: Path to the repository directory
        repo_name: Name of the repository
        published: Version by folder name, from read_published_versions()
        organization: GitHub organization name

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        # Path to the repository directory in the API repo
        repo_path = Path(repo_dir)

        # Get all subdirectories (versions)
        version_dirs = [d for d in repo_path.iterdir() if d.is_dir()
                        and d.name != '.git']
        folders = {}
        for version_dir in version_dirs:
            full_version = published.get(version_dir.name, version_dir.name)
            folders[full_version] = version_dir.name
        versions = sort_versions_and_branches(list(folders))

        # Create entries for switcher.json
        entries = []
        for version in versions:
            entries.append({
                "version": version,
                "url": f"https://{organization}.github.io/api/{repo_name}/{folders[version]}"
            })

        # Write the switcher.json file
        switcher_path = repo_path / "switcher.json"
        with open(switcher_path, "w") as f:
            json.dump(entries, f, indent=4)

        print(
            f"Generated switcher.json for {repo_name} with {len(entries)} versions")
        return True

    except Exception as e:
        print(f"Error generating switcher.json: {e}")
        return False


def remove_superseded_prereleases(repo_dir: str, new_version: str):
    """
    Remove the prerelease docs that new_version replaces.

    A prerelease is replaced by any newer build of the same release. For
    example, deploying 5.0.0-alpha.37 removes 5.0.0-alpha.36, and deploying
    5.0.0 removes every 5.0.0 prerelease. Releases, branches such as main,
    and newer prereleases stay. The sources of removed versions remain in
    their GitHub releases.

    Args:
        repo_dir: Path to the library's directory in the API repo
        new_version: The version being deployed
    """
    try:
        new = version.parse(new_version)
    except version.InvalidVersion:
        # A branch such as main replaces nothing
        return

    for name in sorted(os.listdir(repo_dir)):
        path = os.path.join(repo_dir, name)
        if not os.path.isdir(path):
            continue
        try:
            old = version.parse(name)
        except version.InvalidVersion:
            continue
        if not old.is_prerelease:
            continue
        if old.release != new.release:
            continue
        if old >= new:
            continue
        print(f"Removing {name}, which {new_version} replaces")
        shutil.rmtree(path)


def check_existing_pr(token: str,
                      repo: str,
                      head: str,
                      base: str = "main") -> dict:
    """
    Check if a PR already exists for the given head branch.

    Args:
        token: GitHub Personal Access Token
        repo: Repository (format: owner/repo)
        head: Branch containing changes
        base: Branch to merge into

    Returns:
        dict: PR data if exists, None if no PR exists
    """
    url = f"https://api.github.com/repos/{repo}/pulls"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    owner = repo.split("/")[0]
    qualified_head = head if ":" in head else f"{owner}:{head}"
    params = {
        "head": qualified_head,
        "base": base,
        "state": "open"
    }

    response = requests.get(url, headers=headers, params=params)
    response.raise_for_status()

    prs = response.json()
    return prs[0] if prs else None


def commit_docs(api_repo,
                api_dir: str,
                branch_name: str,
                repo_name: str,
                version: str,
                docs_dir: str,
                organization: str,
                commit_message: str) -> bool:
    """
    Commit a version's docs on top of the newest state of the deploy branch.

    Each call starts again from the remote branch, so after a rejected push it
    keeps what the other deploy pushed.

    Args:
        api_repo: Clone of the API docs repository
        api_dir: Path to that clone
        branch_name: The library's deploy branch
        repo_name: Name of the library's repository
        version: The version being deployed
        docs_dir: Directory containing the built documentation
        organization: GitHub organization name
        commit_message: Message for the commit

    Returns:
        bool: False if main already has these docs or newer ones, so there is
        nothing to push
    """
    api_repo.git.fetch('--prune', 'origin')

    # Continue the branch if it already exists, so the push is a fast
    # forward. Starting it from main and pulling the remote branch in
    # fails once main has commits the branch lacks, such as another
    # repository's merged docs.
    start_point = "origin/main"
    remote_branches = [ref.name for ref in api_repo.remotes.origin.refs]
    if f"origin/{branch_name}" in remote_branches:
        start_point = f"origin/{branch_name}"
    print(f"Switching to branch: {branch_name} (from {start_point})")
    api_repo.git.checkout('-B', branch_name, start_point)

    # Create repo directory if it doesn't exist
    repo_dir = os.path.join(api_dir, repo_name)
    os.makedirs(repo_dir, exist_ok=True)

    source_path = os.path.join(docs_dir, version)
    folder = docs_folder(version)
    dest_path = os.path.join(repo_dir, folder)

    # A deploy of an older patch, such as a re-run, must not replace
    # the docs of a newer one
    published = read_published_versions(repo_dir)
    if is_older_patch(version, published.get(folder)):
        print(f"Skipping {version}: {folder} already holds "
              f"{published[folder]}")
        return False
    published[folder] = version

    # Replace the version's folder rather than copying over it, so
    # pages the new build no longer has don't stay on the site
    if os.path.exists(dest_path):
        print(f"Removing the previous build at {dest_path}")
        shutil.rmtree(dest_path)

    # .doctrees and .buildinfo are Sphinx's build caches, and the
    # theme's *.map source maps are only read by browser developer
    # tools. Readers never load any of them.
    print(f"Copying documentation from {source_path} to {dest_path}")
    shutil.copytree(
        source_path,
        dest_path,
        ignore=shutil.ignore_patterns(".doctrees", ".buildinfo", "*.map"))

    remove_superseded_prereleases(repo_dir, version)

    # Generate the switcher.json file
    generate_switcher_json(repo_dir, repo_name, published, organization)

    api_repo.git.add(A=True)
    if api_repo.git.status('--porcelain'):
        api_repo.git.commit('-m', commit_message)
        return True

    # The build is the same as the published one. If it's only on the deploy
    # branch, carry on, since the deploy that pushed it may have failed to
    # create the pull request.
    print(f"The docs of {repo_name} {version} haven't changed")
    unmerged = api_repo.git.diff(
        '--name-only', 'origin/main', 'HEAD', '--', repo_name)
    return unmerged != ""


def create_pr_or_update_branch_on_api_repo(
    version: str,
    repo_name: str,
    docs_dir: str = "build/api",
    api_repo_url: str = "https://github.com/libhal/api.git",
    organization: str = "libhal",
    branch_name: str = None
) -> bool:
    """
    Create a pull request to the centralized API docs repository or update existing branch.

    Args:
        version: The version tag (e.g. 1.2.3)
        repo_name: Name of the current repository (e.g. libhal-arm)
        docs_dir: Directory containing the built documentation
        api_repo_url: URL of the API docs repository
        organization: GitHub organization name
        branch_name: Optional branch name, defaults to f"{repo_name}-{version}"

    Returns:
        bool: True if successful, False otherwise
    """
    if not HAS_GITPYTHON:
        print("Error:        gitpython is required to create PRs.")
        print("Install with: pip install gitpython")
        return False

    # Generate a branch name if not provided
    if not branch_name:
        branch_name = f"{repo_name}"

    # Create PR using GitHub API (requires GitHub token)
    github_token = os.environ.get('GITHUB_TOKEN')

    if not github_token:
        print("GitHub token not found. Branch pushed but PR not created.")
        print(f"Create a PR manually from branch: {branch_name}")
        return False

    source_path = os.path.join(docs_dir, version)
    if not os.path.exists(source_path):
        print(f"Error: Documentation not found at {source_path}")
        return False

    commit_message = f"Add {repo_name} {version} API documentation"

    # Create a temporary directory to clone the API repo
    with tempfile.TemporaryDirectory() as temp_dir:
        try:
            print(f"Cloning {api_repo_url} into temporary directory...")
            api_repo = Repo.clone_from(api_repo_url, temp_dir)

            # The number is the bot's GitHub user ID, which links the commit to
            # its account
            api_repo.git.config('user.name', 'libhal-docs-bot[bot]')
            api_repo.git.config(
                'user.email',
                '372427345+libhal-docs-bot[bot]@users.noreply.github.com')

            # Format the URL with the token authentication
            auth_url = f"https://x-access-token:{github_token}@github.com/libhal/api.git"

            origin = api_repo.remote("origin")
            if origin.exists():
                print("Updating API repo's 'origin' to use access token")
                origin.set_url(auth_url)
            else:
                print("Adding remote 'origin' with access token")
                origin = api_repo.create_remote("origin", auth_url)

            # A release deploys the docs of main and of its tag at about the
            # same time, to the same branch. GitHub rejects the push that
            # comes second, so redo that commit on top of the first one.
            push_attempts = 5
            for attempt in range(1, push_attempts + 1):
                if not commit_docs(api_repo, temp_dir, branch_name, repo_name,
                                   version, docs_dir, organization,
                                   commit_message):
                    return True
                print("Pushing branch to remote...")
                try:
                    api_repo.git.push('--set-upstream', 'origin', branch_name)
                    break
                except GitCommandError as e:
                    if attempt == push_attempts:
                        raise
                    print(f"Push {attempt} of {push_attempts} failed: {e}")
                    time.sleep(5)

            # Check if PR already exists
            existing_pr = check_existing_pr(
                token=github_token,
                repo=f"{organization}/api",
                head=branch_name,
                base="main"
            )

            if existing_pr:
                print(
                    f"Pull request already exists: {existing_pr['html_url']}")
                print(
                    f"Updated existing PR with new documentation for {repo_name} {version}")
            else:
                create_github_pr(
                    token=github_token,
                    repo=f"{organization}/api",
                    title=commit_message,
                    body=f"Adds API documentation for {repo_name} version {version}",
                    head=branch_name,
                    base="main"
                )
                print(
                    f"Pull request created successfully for {repo_name} {version}")

            return True

        except GitCommandError as e:
            print(f"Git error: {e}")
            return False
        except Exception as e:
            print(f"Error creating PR: {e}")
            return False


def create_github_pr(
    token: str,
    repo: str,
    title: str,
    body: str,
    head: str,
    base: str = "main"
) -> dict:
    """
    Create a pull request using the GitHub API.

    Args:
        token: GitHub Personal Access Token
        repo: Repository (format: owner/repo)
        title: PR title
        body: PR description
        head: Branch containing changes
        base: Branch to merge into

    Returns:
        dict: Response from GitHub API
    """
    url = f"https://api.github.com/repos/{repo}/pulls"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    data = {
        "title": title,
        "body": body,
        "head": head,
        "base": base
    }

    response = requests.post(url, headers=headers, json=data)
    if response.status_code == 422:
        # Another deploy may have created the pull request since we checked
        existing_pr = check_existing_pr(token, repo, head, base)
        if existing_pr:
            return existing_pr
    response.raise_for_status()
    return response.json()


def main():
    parser = argparse.ArgumentParser(
        description="libhal API Documentation Builder")
    subparsers = parser.add_subparsers(
        dest="command", help="Command to execute")

    # Deploy command
    deploy_parser = subparsers.add_parser(
        "deploy",
        help="Deploy documentation to API repo")
    deploy_parser.add_argument(
        "--version",
        required=True,
        help="Version tag (e.g. 1.2.3)")
    deploy_parser.add_argument(
        "--repo-name",
        required=True,
        help="Repository name (e.g. libhal, strong_ptr)")
    deploy_parser.add_argument(
        "--docs-dir",
        default="docs/build/",
        help="Directory containing built docs")
    deploy_parser.add_argument("--api-repo",
                               default="https://github.com/libhal/api.git",
                               help="URL of the API documentation repository")
    deploy_parser.add_argument("--organization", default="libhal",
                               help="GitHub organization name")

    args = parser.parse_args()

    # Check dependencies first
    if args.command == "deploy":
        # For deploy, we need gitpython
        if not HAS_GITPYTHON:
            print("Error: gitpython is required for deployment.")
            print("Install with: pip install gitpython")
            return 1

        success = create_pr_or_update_branch_on_api_repo(
            args.version,
            args.repo_name,
            args.docs_dir,
            args.api_repo,
            args.organization
        )
    else:
        parser.print_help()
        return 1

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
