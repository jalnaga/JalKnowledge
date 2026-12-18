"""실제 CLI에서 원본 보존과 중복 검토 절차를 확인합니다."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CurationTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.env = dict(os.environ, JAL_KNOWLEDGE_HOME=str(root / "home"), PYTHONUTF8="1")
        self.project = root / "project"
        self.central = root / "central"
        self.project.mkdir()
        self.central.mkdir()
        self.cli("init")
        self.cli("init-central", "--repository", "https://example.org/wiki", central=True)
        self.cli("link", str(self.central))
        self.folder = self.project / "knowledge"
        self.ledger = self.folder / ".jal-curation.json"
        self.source = self.folder / "case.md"
        self.source.write_bytes(b"# Case\n")

    def cli(self, *args, central=False, fail=False):
        root = self.central if central else self.project
        result = subprocess.run(
            [sys.executable, "-B", "-m", "jalknowledge", "--root", str(root), *args],
            env=self.env, capture_output=True, encoding="utf8")
        self.assertEqual(result.returncode, int(fail), result.stderr)
        return result.stdout

    def test_reviewed_merge_only(self):
        copy = self.folder / "copy.md"
        copy.write_bytes(b"# Case\r\n")
        self.assertEqual(json.loads(self.cli("curate"))["duplicates"], [["case.md", "copy.md"]])
        args = ("curate", "--merge", "case.md", "copy.md")
        self.cli(*args)
        self.assertFalse(self.ledger.exists())
        self.cli(*args, "--apply")
        before = self.ledger.read_bytes()
        self.cli(*args, "--apply")
        self.cli("curate", "--state", "retired", "case.md", "--apply", fail=True)
        self.assertEqual(copy.read_bytes(), b"# Case\r\n")
        copy.write_bytes(b"other")
        self.cli(*args, "--apply", fail=True)
        self.assertEqual(before, self.ledger.read_bytes())
        self.cli("curate", "--state", "pending", "../outside.md", "--apply", fail=True)

    def test_candidate_review_and_revision(self):
        args = ("submit", "case.md", "--project", "alpha")
        self.source.write_bytes(b"# Case\r\n")
        self.cli(*args)
        self.assertFalse((self.central / ".jal-knowledge/review-queue.json").exists())
        self.cli(*args, "--apply")
        queue = json.loads(self.cli("review", central=True))["entries"]
        key, item = next(iter(queue.items()))
        self.assertEqual(item["sha256"], sha256(b"# Case\n").hexdigest())
        self.source.write_bytes(b"# Case\n")
        review = ("review", key, "--state", "curated", "--digest", item["sha256"], "--apply")
        self.cli(*review, central=True)
        self.cli(*args, "--apply")
        self.assertEqual(json.loads(self.cli("review", central=True))["entries"][key]["status"], "curated")
        self.source.write_bytes(b"# Updated")
        self.cli(*args, "--apply")
        self.cli(*review, central=True, fail=True)
        changed = json.loads(self.cli("review", central=True))["entries"]
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[key]["status"], "pending")
        self.assertEqual(changed[key]["history"][0]["sha256"], item["sha256"])

    def test_invalid_registry_and_lock(self):
        args = ("curate", "--state", "pending", "case.md", "--apply")
        lock = self.project / ".jal-knowledge/.write.lock"
        lock.touch()
        self.cli(*args, fail=True)
        self.assertFalse(self.ledger.exists())
        lock.unlink()
        self.ledger.write_bytes(b"{")
        self.cli(*args, fail=True)
        self.assertEqual(self.ledger.read_bytes(), b"{")
