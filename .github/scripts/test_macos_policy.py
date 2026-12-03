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

"""Exercise the workflow's actual policy script against real PR histories."""

import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1] / "workflows/macos_policy.yml"
# The policy is the workflow's only shell step; execute it without a YAML
# dependency so these tests also run on a stock GitHub Ubuntu runner.
POLICY = textwrap.dedent(WORKFLOW.read_text().split("        run: |\n", 1)[1])


class MacosPolicyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "commit.gpgsign", "false")
        # A marker already in the base branch must not opt in a PR.
        self.commit("Base [trigger-mac-action]")
        self.base = self.git("rev-parse", "HEAD")
        self.commit("A normal PR commit")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo,
                                       text=True).strip()

    def commit(self, message):
        self.git("-c", "core.hooksPath=/dev/null", "commit", "-q",
                 "--allow-empty", "-m", message)

    def enabled(self, event="pull_request", ref="refs/pull/1/merge",
                action="synchronize"):
        output = self.repo / "output"
        output.write_text("")
        env = dict(os.environ, EVENT_NAME=event, EVENT_REF=ref,
                   EVENT_ACTION=action, BASE_SHA=self.base,
                   HEAD_SHA=self.git("rev-parse", "HEAD"),
                   GITHUB_OUTPUT=str(output))
        subprocess.run(["bash", "-e", "-o", "pipefail", "-c", POLICY],
                       cwd=self.repo, env=env, check=True, capture_output=True)
        return output.read_text().strip() == "enabled=true"

    def test_main_push_runs_macos(self):
        self.assertTrue(self.enabled(event="push", ref="refs/heads/main"))

    def test_main_manual_run_and_schedule_run_macos(self):
        for event in ["workflow_dispatch", "schedule"]:
            with self.subTest(event=event):
                self.assertTrue(self.enabled(event=event, ref="refs/heads/main"))

    def test_other_branches_skip_macos(self):
        self.assertFalse(self.enabled(event="push", ref="refs/heads/feature"))

    def test_tag_push_skips_macos(self):
        self.assertFalse(self.enabled(event="push", ref="refs/tags/1.0.0"))

    def test_published_releases_keep_macos_packages(self):
        self.assertTrue(self.enabled(event="release", action="published",
                                     ref="refs/tags/1.0.0"))

    def test_other_release_events_skip_macos(self):
        self.assertFalse(self.enabled(event="release", action="edited",
                                      ref="refs/tags/1.0.0"))

    def test_pr_does_not_inherit_marker_from_base(self):
        self.assertFalse(self.enabled())

    def test_marker_in_commit_subject_opts_in(self):
        self.commit("Check Mac [trigger-mac-action]")
        self.assertTrue(self.enabled())

    def test_marker_in_commit_body_opts_in(self):
        self.commit("Check Mac\n\n[trigger-mac-action]")
        self.assertTrue(self.enabled())

    def test_marker_in_earlier_pr_commit_opts_in(self):
        self.commit("Check Mac [trigger-mac-action]")
        self.commit("Latest commit without marker")
        self.assertTrue(self.enabled())

    def test_similar_phrase_does_not_opt_in(self):
        self.commit("trigger-mac-action without brackets")
        self.assertFalse(self.enabled())

    def test_pr_target_does_not_bypass_opt_in_on_main(self):
        self.assertFalse(self.enabled(event="pull_request_target",
                                      ref="refs/heads/main"))

    def test_commit_message_is_never_executed(self):
        self.commit("[trigger-mac-action] $(touch executed)")
        self.assertTrue(self.enabled())
        self.assertFalse((self.repo / "executed").exists())


if __name__ == "__main__":
    unittest.main()
