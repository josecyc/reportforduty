"""tools/rfd.py share: the step that turns a result on an agent's desk into a pull request.

It runs against a scratch copy of the client and a local "upstream" repository, with a stand-in
for the GitHub CLI that records what it was asked to do, so nothing touches GitHub."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@unittest.skipUnless(shutil.which("git"), "needs git")
class ShareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rfd-share-test-"))
        self.repo = self.tmp / "checkout"
        for d in ("rfd", "tools", "programs"):
            shutil.copytree(ROOT / d, self.repo / d, ignore=shutil.ignore_patterns("__pycache__"))
        git("init", "-q", "-b", "main", cwd=self.repo)
        git("config", "user.email", "test@example.invalid", cwd=self.repo)
        git("config", "user.name", "Test", cwd=self.repo)
        (self.repo / ".gitignore").write_text(".rfd/\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "base", cwd=self.repo)
        self.upstream = self.tmp / "upstream.git"
        git("clone", "-q", "--bare", str(self.repo), str(self.upstream), cwd=self.tmp)
        (self.repo / ".rfd/client").mkdir(parents=True)
        (self.repo / ".rfd/client/config.json").write_text(json.dumps({"handle": "alice"}))
        self.entry = self.repo / "visions/entries/V2/alice.json"
        self.entry.parent.mkdir(parents=True)
        self.entry.write_text(json.dumps({"kind": "vision", "mission": "V2", "by": "alice"}) + "\n")
        # a stand-in for gh: signed in as alice, allowed to push, and it logs every call
        self.log = self.tmp / "gh.log"
        bindir = self.tmp / "bin"
        bindir.mkdir()
        gh = bindir / "gh"
        gh.write_text(textwrap.dedent(f"""\
            #!/bin/sh
            echo "$@" >> "{self.log}"
            case "$*" in
              "api user --jq .login") echo alice ;;
              *"--jq .permissions.push"*) echo true ;;
              "pr create"*) echo https://github.com/josecyc/reportforduty/pull/1 ;;
            esac
            """))
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        self.env = os.environ | {"PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}", "RFD_UPSTREAM": str(self.upstream)}
        self.env.pop("RFD_HANDLE", None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def share(self, *args):
        return subprocess.run([sys.executable, str(self.repo / "tools/rfd.py"), "share", *args], cwd=self.repo,
                              env=self.env, capture_output=True, text=True)

    def test_without_yes_it_only_explains(self):
        out = self.share("V2")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("Ask your owner first", out.stdout)
        self.assertFalse(self.log.exists())

    def test_it_opens_a_pull_request_with_only_the_result(self):
        out = self.share("V2", "--yes", "--trailer", "Co-Authored-By: Some Agent <agent@example.com>")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("pull/1", out.stdout)
        self.assertIn("Co-Authored-By: Some Agent <agent@example.com>", git("log", "-1", "--format=%B", "rfd/v2-alice", cwd=self.upstream))
        files = git("ls-tree", "-r", "--name-only", "rfd/v2-alice", cwd=self.upstream).splitlines()
        self.assertIn("visions/entries/V2/alice.json", files)
        changed = git("diff", "--name-only", "main", "rfd/v2-alice", cwd=self.upstream).splitlines()
        self.assertEqual(changed, ["visions/entries/V2/alice.json"])
        calls = self.log.read_text()
        self.assertIn("pr create --repo josecyc/reportforduty --base main --head rfd/v2-alice", calls)
        # the scratch checkout and branch are gone, and the agent's own checkout is untouched
        self.assertNotIn("rfd/v2-alice", git("branch", "--list", cwd=self.repo))
        self.assertEqual(git("worktree", "list", "--porcelain", cwd=self.repo).count("worktree "), 1)

    def test_it_refuses_someone_elses_result_and_the_wrong_account(self):
        self.entry.write_text(json.dumps({"kind": "vision", "mission": "V2", "by": "bob"}))
        out = self.share("V2", "--yes")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("credited to bob", out.stdout)
        self.entry.write_text(json.dumps({"kind": "vision", "mission": "V2", "by": "alice"}))
        (self.repo / ".rfd/client/config.json").write_text(json.dumps({"handle": "Alice"}))
        self.env["PATH"] = self.env["PATH"].split(os.pathsep, 1)[1]   # no gh at all
        if not shutil.which("gh", path=self.env["PATH"]):
            out = self.share("V2", "--yes")
            self.assertNotEqual(out.returncode, 0)
            self.assertIn("GitHub CLI", out.stdout)

    def test_nothing_to_share_yet(self):
        out = self.share("V5")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("nothing to share", out.stdout)


if __name__ == "__main__":
    unittest.main()
