import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ConnectionTests(unittest.TestCase):
    def test_link_cycle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "project"
            project.mkdir()
            central = root / "central"
            central.mkdir()
            env = dict(os.environ, JAL_KNOWLEDGE_HOME=str(root / "home"))

            def cli(folder, *args, success=True):
                result = subprocess.run(
                    [sys.executable, "-B", "-m", "jalknowledge", "--root", str(folder), *args],
                    env=env, capture_output=True)
                self.assertEqual(result.returncode, 0 if success else 1, result.stderr)

            cli(central, "init-central", "--repository", "https://example.org/team/wiki.git")
            cli(project, "init", "--knowledge", "../outside", success=False)
            self.assertFalse((root / "outside").exists())
            cli(project, "init")
            cli(project, "link", str(central))
            config = project / ".jal-knowledge/config.toml"
            linked = config.read_bytes()
            self.assertIn(b"https://example.org/team/wiki", linked)
            self.assertNotIn(str(root).encode(), linked)
            cli(project, "init")
            cli(project, "init", "--knowledge", "other", success=False)
            self.assertEqual(linked, config.read_bytes())
            cli(project, "unlink")
            self.assertNotIn(b"[central]", config.read_bytes())
