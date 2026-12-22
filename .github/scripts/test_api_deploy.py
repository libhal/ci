#!/usr/bin/env python3

# Copyright 2026 Khalil Estell and the libhal contributors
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
Tests for api_deploy.py. Each test deploys to a throwaway git repository that
stands in for libhal/api. Nothing reaches GitHub: git is configured to push to
that repository instead, and the GitHub API calls are replaced.

Requires gitpython, packaging and requests.

Usage:
    python3 -m unittest discover -s .github/scripts -p "test_*.py"
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import git
import requests

import api_deploy

LIBRARY = "libhal"
LIBRARY_URL = "https://libhal.github.io/api/libhal"
PUSH_URL = "https://x-access-token:dummy@github.com/libhal/api.git"


class ApiDeployTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)
        self.api = self.root / "api.git"
        self.docs = self.root / "docs"

        # Use only this git configuration, which sends pushes to self.api
        config = self.root / "gitconfig"
        config.write_text(
            f'[url "{self.api}"]\n'
            f"    insteadOf = {PUSH_URL}\n"
            "[user]\n"
            "    name = Test\n"
            "    email = test@example.com\n")
        self.replace(mock.patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": str(config),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GITHUB_TOKEN": "dummy",
        }))

        # Tests never reach the GitHub API, and don't wait between pushes
        self.find_pr = self.replace(mock.patch("api_deploy.check_existing_pr"))
        self.find_pr.return_value = {"html_url": "existing"}
        self.post = self.replace(mock.patch("api_deploy.requests.post"))
        self.sleep = self.replace(mock.patch("api_deploy.time.sleep"))

    def replace(self, patcher):
        """Apply a mock.patch until the test ends"""
        self.addCleanup(patcher.stop)
        return patcher.start()

    def git(self, *args):
        subprocess.run(["git", *args], check=True, capture_output=True)

    def publish(self, folders, files=()):
        """
        Create the API repository.

        folders gives the version each folder of the library holds, such as
        {"4.23": "4.23.2"}. files are extra files to put in the library.
        """
        work = self.root / "work"
        self.git("init", "-q", "--bare", "-b", "main", str(self.api))
        self.git("clone", "-q", str(self.api), str(work))
        entries = []
        for folder, version in folders.items():
            page = work / LIBRARY / folder / "index.html"
            page.parent.mkdir(parents=True)
            page.write_text(f"old {version}")
            entries.append({
                "version": version, "url": f"{LIBRARY_URL}/{folder}"})
        (work / LIBRARY / "switcher.json").write_text(json.dumps(entries))
        for name in files:
            file = work / LIBRARY / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("old")
        self.git("-C", str(work), "add", "-A")
        self.git("-C", str(work), "commit", "-q", "-m", "Publish")
        self.git("-C", str(work), "push", "-q", "origin", "main")

    def create_deploy_branch(self):
        self.git("-C", str(self.api), "branch", LIBRARY, "main")

    def merge_deploy_branch(self, delete=True):
        """Squash merge the deploy branch into main, as libhal/api does"""
        work = str(self.root / "work")
        self.git("-C", work, "fetch", "-q", "origin")
        self.git("-C", work, "merge", "--squash", f"origin/{LIBRARY}")
        self.git("-C", work, "commit", "-q", "-m", "Merge")
        self.git("-C", work, "push", "-q", "origin", "main")
        if delete:
            self.git("-C", str(self.api), "branch", "-D", LIBRARY)

    def deploy(self, version, files=()):
        """Deploy a build that holds index.html and the given extra files"""
        build = self.docs / version
        build.mkdir(parents=True, exist_ok=True)
        (build / "index.html").write_text(f"new {version}")
        for name in files:
            file = build / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("new")
        return api_deploy.create_pr_or_update_branch_on_api_repo(
            version, LIBRARY, str(self.docs), str(self.api), "libhal")

    def deployed(self):
        """Get the text of each of the library's files on its branch"""
        clone = Path(tempfile.mkdtemp(dir=self.root)) / "clone"
        self.git("clone", "-q", "-b", LIBRARY, str(self.api), str(clone))
        files = {}
        for path in (clone / LIBRARY).rglob("*"):
            if path.is_file():
                name = path.relative_to(clone / LIBRARY).as_posix()
                files[name] = path.read_text()
        return files

    def assert_deployed(self, pages, menu):
        """
        Check the text of every page and the version menu.

        menu gives the folder of each version, in the menu's order.
        """
        files = self.deployed()
        entries = []
        for version, folder in menu.items():
            entries.append({
                "version": version, "url": f"{LIBRARY_URL}/{folder}"})
        self.assertEqual(json.loads(files.pop("switcher.json")), entries)
        self.assertEqual(files, pages)

    def before_push(self, action):
        """Run action(push_number) before each push that a deploy makes"""
        execute = git.cmd.Git.execute
        pushes = []

        def execute_with_action(command_runner, command, *args, **kwargs):
            if "push" in command:
                pushes.append(command)
                action(len(pushes))
            return execute(command_runner, command, *args, **kwargs)

        self.replace(mock.patch.object(
            git.cmd.Git, "execute", execute_with_action))
        return pushes

    # ============================ Copied files ============================

    def test_deploy_replaces_the_previous_build(self):
        # Setup
        self.publish({"main": "main"}, ["main/stale.html"])

        # Exercise
        result = self.deploy("main", ["_static/style.css"])

        # Verify
        self.assertTrue(result)
        self.assert_deployed(
            {"main/index.html": "new main", "main/_static/style.css": "new"},
            {"main": "main"})

    def test_caches_and_source_maps_are_not_published(self):
        # Setup
        self.publish({"main": "main"})

        # Exercise
        result = self.deploy("main", [
            ".buildinfo",
            ".doctrees/environment.pickle",
            "_static/style.css.map",
        ])

        # Verify
        self.assertTrue(result)
        self.assert_deployed(
            {"main/index.html": "new main"}, {"main": "main"})

    def test_missing_build_fails(self):
        # Setup
        self.publish({"main": "main"})

        # Exercise
        result = api_deploy.create_pr_or_update_branch_on_api_repo(
            "4.23.2", LIBRARY, str(self.docs), str(self.api), "libhal")

        # Verify
        self.assertFalse(result)

    # ============================ Same build ==============================

    def test_unchanged_docs_are_not_pushed(self):
        # Setup: main already has this build
        self.publish({"main": "main"})
        self.assertTrue(self.deploy("main"))
        self.merge_deploy_branch()
        self.find_pr.return_value = None
        pushes = self.before_push(lambda push_number: None)

        # Exercise
        result = self.deploy("main")

        # Verify
        self.assertTrue(result)
        self.assertEqual(pushes, [])
        self.post.assert_not_called()

    def test_unchanged_docs_on_a_merged_branch_are_not_pushed(self):
        # Setup: main already has this build, and the branch wasn't deleted
        self.publish({"main": "main"})
        self.assertTrue(self.deploy("main"))
        self.merge_deploy_branch(delete=False)
        self.find_pr.return_value = None
        pushes = self.before_push(lambda push_number: None)

        # Exercise
        result = self.deploy("main")

        # Verify
        self.assertTrue(result)
        self.assertEqual(pushes, [])
        self.post.assert_not_called()

    def test_unchanged_docs_get_their_missing_pull_request(self):
        # Setup: the docs were pushed, but creating the pull request failed
        self.publish({"main": "main"})
        self.find_pr.return_value = None
        self.refuse_pull_request()
        self.deploy("main")
        self.post.reset_mock()

        # Exercise
        self.deploy("main")

        # Verify
        self.post.assert_called_once()

    # ========================== Version folders ===========================

    def test_patch_replaces_the_older_patch(self):
        # Setup
        self.publish({"4.22": "4.22.0", "4.23": "4.23.2"})

        # Exercise
        result = self.deploy("4.23.10")

        # Verify
        self.assertTrue(result)
        self.assert_deployed(
            {"4.22/index.html": "old 4.22.0", "4.23/index.html": "new 4.23.10"},
            {"4.22.0": "4.22", "4.23.10": "4.23"})

    def test_older_patch_is_skipped(self):
        # Setup
        self.publish({"4.23": "4.23.10"})
        self.create_deploy_branch()

        # Exercise
        result = self.deploy("4.23.2")

        # Verify
        self.assertTrue(result)
        self.assert_deployed(
            {"4.23/index.html": "old 4.23.10"}, {"4.23.10": "4.23"})

    def test_alpha_replaces_only_older_alphas_of_its_release(self):
        # Setup
        self.publish({
            "main": "main",
            "4.23": "4.23.2",
            "5.0.0-alpha.9": "5.0.0-alpha.9",
            "5.0.0-alpha.11": "5.0.0-alpha.11",
            "6.0.0-alpha.1": "6.0.0-alpha.1",
        })

        # Exercise
        result = self.deploy("5.0.0-alpha.10")

        # Verify
        self.assertTrue(result)
        self.assert_deployed(
            {
                "main/index.html": "old main",
                "4.23/index.html": "old 4.23.2",
                "5.0.0-alpha.10/index.html": "new 5.0.0-alpha.10",
                "5.0.0-alpha.11/index.html": "old 5.0.0-alpha.11",
                "6.0.0-alpha.1/index.html": "old 6.0.0-alpha.1",
            },
            {
                "main": "main",
                "4.23.2": "4.23",
                "5.0.0-alpha.10": "5.0.0-alpha.10",
                "5.0.0-alpha.11": "5.0.0-alpha.11",
                "6.0.0-alpha.1": "6.0.0-alpha.1",
            })

    def test_release_replaces_its_alphas(self):
        # Setup
        self.publish({"main": "main", "5.0.0-alpha.37": "5.0.0-alpha.37"})

        # Exercise
        result = self.deploy("5.0.0")

        # Verify
        self.assertTrue(result)
        self.assert_deployed(
            {"main/index.html": "old main", "5.0/index.html": "new 5.0.0"},
            {"main": "main", "5.0.0": "5.0"})

    # =========================== Rejected push ============================

    def check_deploy_after_competing_push(self):
        # Setup
        def deploy_main_first(push_number):
            if push_number == 1:
                self.assertTrue(self.deploy("main"))

        pushes = self.before_push(deploy_main_first)

        # Exercise
        result = self.deploy("5.0.0-alpha.37")

        # Verify: the alpha's rejected push, main's push, the alpha's retry
        self.assertTrue(result)
        self.assertEqual(len(pushes), 3)
        self.sleep.assert_called_once()
        self.assert_deployed(
            {
                "main/index.html": "new main",
                "5.0.0-alpha.37/index.html": "new 5.0.0-alpha.37",
            },
            {"main": "main", "5.0.0-alpha.37": "5.0.0-alpha.37"})

    def test_retry_keeps_a_competing_deploy_on_an_existing_branch(self):
        self.publish({"main": "main", "5.0.0-alpha.36": "5.0.0-alpha.36"})
        self.create_deploy_branch()
        self.check_deploy_after_competing_push()

    def test_retry_keeps_a_competing_deploy_on_a_new_branch(self):
        self.publish({"main": "main", "5.0.0-alpha.36": "5.0.0-alpha.36"})
        self.check_deploy_after_competing_push()

    def test_deploy_fails_after_five_rejected_pushes(self):
        # Setup
        self.publish({"main": "main"})
        hook = self.api / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        pushes = self.before_push(lambda push_number: None)

        # Exercise
        result = self.deploy("main")

        # Verify
        self.assertFalse(result)
        self.assertEqual(len(pushes), 5)

    # ============================ Pull request ============================

    def test_existing_pull_request_is_reused(self):
        # Setup
        self.publish({"main": "main"})

        # Exercise
        result = self.deploy("main")

        # Verify
        self.assertTrue(result)
        self.post.assert_not_called()

    def test_pull_request_is_created_when_there_is_none(self):
        # Setup
        self.publish({"main": "main"})
        self.find_pr.return_value = None
        self.post.return_value.status_code = 201

        # Exercise
        result = self.deploy("main")

        # Verify
        self.assertTrue(result)
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.kwargs["json"]["head"], LIBRARY)

    def test_pull_request_created_by_a_competing_deploy_is_used(self):
        # Setup: none at the first check, then GitHub refuses a second one
        self.publish({"main": "main"})
        self.find_pr.side_effect = [None, {"html_url": "competing"}]
        self.refuse_pull_request()

        # Exercise
        result = self.deploy("main")

        # Verify
        self.assertTrue(result)

    def test_deploy_fails_when_github_refuses_the_only_pull_request(self):
        # Setup
        self.publish({"main": "main"})
        self.find_pr.return_value = None
        self.refuse_pull_request()

        # Exercise
        result = self.deploy("main")

        # Verify
        self.assertFalse(result)

    def refuse_pull_request(self):
        response = requests.Response()
        response.status_code = 422
        self.post.return_value = response


if __name__ == "__main__":
    unittest.main()
