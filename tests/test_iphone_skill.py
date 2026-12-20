"""Exercise the Mac-only link helper with disposable client homes on both CI hosts."""

import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

main = runpy.run_path(str(Path(__file__).resolve().parents[1] / "macos/iphone_skill.py"))["main"]


class IPhoneSkillTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="iphone skill ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "home"
        checkout = self.home.parent / "vibe-coding"
        self.skill = checkout / "skills/iphone-use"
        (self.skill / "references").mkdir(parents=True)
        (self.skill / "SKILL.md").write_text("---\nname: iphone-use\n---\n")
        for name in ("mac", "home-screen", "reminders"):
            (self.skill / "references" / (name + ".md")).touch()
        self.args = ["--source", str(checkout), "claude", "codex", "hermes"]
        self.links = [self.home / name / "iphone-use" for name in
                      (".claude/skills", ".agents/skills", ".hermes/skills/apple")]
        for mock in (patch.dict(os.environ, {"HOME": str(self.home)}, clear=True),
                     patch.object(sys, "platform", "darwin")):
            mock.start()
            self.addCleanup(mock.stop)

    def test_preview_and_repeated_apply(self):
        self.assertEqual(main(self.args), 0)
        self.assertFalse(self.home.exists())
        for _ in range(2):
            self.assertEqual(main(self.args + ["--apply"]), 0)
            for link in self.links:
                self.assertTrue(link.is_symlink())
                self.assertEqual(link.resolve(), self.skill)

    def test_foreign_dangling_and_private_paths_survive(self):
        private, foreign, dangling = self.links
        private.mkdir(parents=True)
        for link in (foreign, dangling):
            link.parent.mkdir(parents=True)
        foreign.symlink_to(private)
        dangling.symlink_to(self.home / "missing")
        self.assertEqual(main(self.args + ["--apply"]), 1)
        self.assertFalse(private.is_symlink())
        self.assertEqual(foreign.resolve(), private)
        self.assertEqual(os.readlink(dangling), str(self.home / "missing"))

    def test_existing_codex_copy_blocks_whole_batch(self):
        (self.home / ".codex/skills/iphone-use").mkdir(parents=True)
        self.assertEqual(main(self.args + ["--apply"]), 1)
        self.assertFalse(any(os.path.lexists(link) for link in self.links))

    def test_one_custom_client(self):
        os.environ["AGENTS_HOME"] = str(self.home / "custom")
        self.assertEqual(main(self.args[:2] + ["codex", "--apply"]), 0)
        self.assertEqual((self.home / "custom/skills/iphone-use").resolve(), self.skill)
        self.assertFalse(any(os.path.lexists(link) for link in self.links))

    def test_incomplete_checkout(self):
        (self.skill / "references/reminders.md").unlink()
        with self.assertRaises(SystemExit) as error:
            main(self.args + ["--apply"])
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.home.exists())

    def test_linux_skips(self):
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(main(self.args + ["--apply"]), 0)
        self.assertFalse(self.home.exists())


if __name__ == "__main__":
    unittest.main()
