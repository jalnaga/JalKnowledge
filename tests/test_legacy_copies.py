"""제출 근거가 확인될 때만 원본과 사본을 연결합니다."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jalknowledge.curation import migrate_copies
from jalknowledge.legacy_copies import discover


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


class LegacyCopiesTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name) / "project"
        self.central = Path(temp.name) / "central"
        self.url = "https://example.org/team/wiki"
        for root in [self.project, self.central]:
            settings = f'schema=1\nknowledge="docs"\nrole="{root.name}"\n'
            legacy = dict(schema_version=1, id=root.name)
            if root == self.project:
                settings += "[central]\n"
                legacy.update(central_remote=self.url, central_id="central")
            config = root / ".jal-knowledge"
            write(config / "config.toml", (settings + f'repository="{self.url}"').encode())
            write(config / "legacy" / (root.name + ".json"), json.dumps(legacy).encode())
        self.source = "docs/outbox/topic/example.md"
        self.content = b"# Example\n"
        self.digest = sha256(self.content).hexdigest()
        write(self.project / self.source, self.content)

    def bundle(self, title):
        candidate = json.dumps(dict(project_id="project", title=title, evidence={
            "references": [{"type": "file", "value": self.source}]})).encode()
        folder = self.central / "docs/inbox/project" / sha256(candidate).hexdigest()
        write(folder / "candidate.json", candidate)
        copy = write(folder / "evidence" / self.source, b"# Example\r\n")
        manifest = dict(schema_version=1, project_id="project", central_id="central",
                        central_remote=self.url, candidate_sha256=folder.name,
                        evidence_files=[dict(source_path=self.source, sha256=self.digest,
                                             bundle_path=copy.relative_to(self.central).as_posix())])
        write(folder / "manifest.json", json.dumps(manifest).encode())
        return folder

    def test_repeated_submission_and_changed_source(self):
        self.bundle("first")
        self.bundle("second")
        result = discover(self.project, self.central)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["project"], "outbox/topic/example.md")
        self.assertEqual(result[0]["sha256"], self.digest)
        write(self.project / self.source, b"changed")
        self.assertFalse(discover(self.project, self.central))

    def test_unverified_records_do_not_hide_matches(self):
        valid = self.bundle("valid")
        write(self.bundle("changed") / "evidence" / self.source, b"changed")
        write(self.bundle("forged") / "candidate.json", b"{}")
        write(self.bundle("broken") / "manifest.json", b"{")
        for field, value in [("project_id", "other"), ("central_id", "other"),
                             ("central_remote", None), ("bundle_path", "../example.md"),
                             ("sha256", "0" * 64)]:
            path = self.bundle(field) / "manifest.json"
            manifest = json.loads(path.read_bytes())
            record = manifest if field in manifest else manifest["evidence_files"][0]
            record[field] = value
            write(path, json.dumps(manifest).encode())
        result = discover(self.project, self.central)
        self.assertEqual(len(result), 1)
        self.assertIn(valid.name, result[0]["central"])

    def test_repeated_curation_keeps_representative(self):
        self.bundle("second")
        self.bundle("first")
        data = {"schema": 1, "entries": {}}
        path = self.central / "docs/.jal-curation.json"

        def apply():
            with redirect_stdout(StringIO()):
                migrate_copies(self.project, self.project / "docs", self.central, data, True)
            entries = json.loads(path.read_bytes())["entries"]
            return [name for name, item in entries.items() if item["status"] == "curated"]

        original = apply()
        self.assertEqual(len(original), 1)
        self.bundle("third")
        self.assertEqual(apply(), original)
        self.assertEqual(len(data["central_copies"]), 3)
        before = path.read_bytes()
        self.assertEqual(apply(), original)
        self.assertEqual(before, path.read_bytes())
