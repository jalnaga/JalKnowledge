"""구형 관리 자료 정리에서 원본과 사용자 변경을 보호하는지 검증합니다."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from jalknowledge.migration import retire


class MigrationTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.version = self.write(".jal-harness-version", "0.6.13\n")
        self.guide = self.write("AGENTS.md", "사용자 지침")
        self.knowledge = self.write(".ai_planning/knowledge/note.md", "원문")
        self.project = self.write(".jal-harness/project.json", '{"id": "local"}')
        self.snapshot = self.write(".jal-harness/snapshot/central/demo.md", "사본")
        digest = sha256(self.snapshot.read_bytes()).hexdigest()
        self.write(".jal-harness/snapshot.json", json.dumps({"files": {"demo.md": digest}}))
        self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.org",
                 "commit", "-qm", "fixture")

    def test_preview_apply_repeat(self):
        preview = StringIO()
        with redirect_stdout(preview):
            retire(self.root, False)
        self.assertIn(".jal-harness/snapshot/central/demo.md", preview.getvalue())
        self.assertFalse(self.git("status", "--porcelain"))
        self.write(".jal-knowledge/config.toml", "schema = 1")
        self.write(".jal-knowledge/.write.lock", "")
        with redirect_stdout(StringIO()):
            retire(self.root, True)
        self.assertFalse(self.snapshot.exists())
        self.assertFalse(self.project.exists())
        self.assertEqual(self.guide.read_text(encoding="utf-8"), "사용자 지침")
        self.assertEqual(self.knowledge.read_text(encoding="utf-8"), "원문")
        backup = self.root / ".jal-knowledge/legacy/project.json"
        self.assertEqual(backup.read_bytes(), b'{"id": "local"}')
        self.commit()
        retire(self.root, True)
        self.assertFalse(self.git("status", "--porcelain"))

    def test_modified_snapshot(self):
        self.snapshot.write_text("수정", encoding="utf-8")
        self.commit()
        with self.assertRaisesRegex(ValueError, "스냅샷"):
            retire(self.root, True)
        self.assertTrue(self.version.exists())

    def test_dirty_worktree(self):
        self.write("draft.md", "작업 중")
        with self.assertRaisesRegex(ValueError, "미커밋"), redirect_stdout(StringIO()):
            retire(self.root, True)
        self.assertTrue(self.version.exists())
        self.assertTrue(self.project.exists())

    def test_existing_backup(self):
        self.write(".jal-knowledge/legacy/project.json", "{}")
        with self.assertRaisesRegex(ValueError, "보존 경로"):
            retire(self.root, True)
        self.assertTrue(self.project.exists())
