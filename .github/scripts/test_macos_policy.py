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

import json
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1] / "workflows/macos_policy.yml"
# Execute the actual github-script body with a mocked API, without requiring
# a YAML or Octokit dependency in the test environment.
POLICY = textwrap.dedent(WORKFLOW.read_text().split("          script: |\n", 1)[1])
HARNESS = r"""
const assert = require('assert');
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
let calls = 0;
const outputs = {};
const github = { rest: { repos: {
  async compareCommitsWithBasehead(options) {
    calls++;
    assert.strictEqual(options.owner, 'libhal');
    assert.strictEqual(options.repo, 'example');
    assert.strictEqual(options.basehead, 'base...head');
    assert.strictEqual(options.per_page, 100);
    if (input.failApi) throw new Error('API unavailable');
    const start = (options.page - 1) * options.per_page;
    return { data: { commits: input.messages.slice(start, start + 100)
      .map(message => ({ commit: { message } })) } };
  }
} } };
const context = {
  eventName: input.event,
  ref: input.ref,
  repo: { owner: 'libhal', repo: 'example' },
  payload: { action: input.action,
    pull_request: { base: { sha: 'base' }, head: { sha: 'head' } } }
};
const core = { setOutput(name, value) { outputs[name] = value; } };
const AsyncFunction = Object.getPrototypeOf(async function() {}).constructor;
new AsyncFunction('github', 'context', 'core', input.policy)(github, context, core)
  .then(() => console.log(JSON.stringify({ outputs, calls })))
  .catch(error => { console.error(error); process.exitCode = 1; });
"""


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
                action="synchronize", messages=None, fail_api=False):
        if messages is None:
            log = self.git("log", "--reverse", "--format=%B%x00",
                           f"{self.base}..HEAD")
            messages = [message.strip() for message in log.split("\0")
                        if message.strip()]
        payload = dict(event=event, ref=ref, action=action, messages=messages,
                       failApi=fail_api, policy=POLICY)
        result = subprocess.run(["node", "-e", HARNESS], cwd=self.repo,
                                input=json.dumps(payload), text=True,
                                check=True, capture_output=True)
        result = json.loads(result.stdout)
        self.api_calls = result["calls"]
        return result["outputs"]["enabled"] == "true"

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

    def test_marker_beyond_250_commits_opts_in(self):
        messages = ["No marker"] * 300 + ["[trigger-mac-action]"]
        self.assertTrue(self.enabled(messages=messages))
        self.assertEqual(4, self.api_calls)

    def test_all_pages_without_a_marker_skip_macos(self):
        self.assertFalse(self.enabled(messages=["No marker"] * 205))
        self.assertEqual(3, self.api_calls)

    def test_main_does_not_call_the_api(self):
        self.assertTrue(self.enabled(event="push", ref="refs/heads/main"))
        self.assertEqual(0, self.api_calls)

    def test_api_error_fails_instead_of_silently_skipping(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.enabled(fail_api=True)


if __name__ == "__main__":
    unittest.main()
