"""Offline CLI tests. No provider, credentials or user config involved."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


class Generation(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="test prompts ")
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.cli = self.path / "fake.py"
        self.cli.write_text("""
import sys
from pathlib import Path
from PIL import Image
Path('sent').write_text(sys.argv[sys.argv.index('--prompt')+1])
Image.new('RGB',(8,8)).save(sys.argv[sys.argv.index('-o')+1])
""", encoding="utf-8")
        self.call("--card", BASE / "assets/character_card_template.json")
        self.file = self.path / "prompts.json"
        self.data = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(len(self.data["prompts"]), 3)
        self.data["prompts"]["portrait"].update(en="Reviewed portrait", en_cjk=True)
        self.file.write_text(json.dumps(self.data), encoding="utf-8")
        self.cmd = ["--prompts", self.file, "--views", "portrait", "--generate"]

    def call(self, *args, answer="", ok=True):
        p = subprocess.run([sys.executable, "-B", "-X", "utf8", BASE/"scripts/generate.py",
                            "--out", ".", *args], input=answer, capture_output=True, cwd=self.path,
                           env={**os.environ, "RUNNINGHUB_CLI": str(self.cli)}, encoding="utf-8")
        self.assertEqual(p.returncode == 0, ok, p.stderr + p.stdout)
        return p.returncode

    def test_closed(self):
        for answer in ("", "\n", "n\n", "maybe\n"):
            self.call(*self.cmd, answer=answer, ok=False)
        for args in (["--card", self.file], ["--card", self.file, "--generate"],
                     ["--prompts", self.file, "--generate", "--yes"],
                     self.cmd + ["--provider", "openai", "--ref-image", self.file],
                     self.cmd + ["--views", "unknown"], self.cmd + ["--views", "portrait,portrait"]):
            self.call(*args, ok=False)
        self.assertFalse((self.path/"sent").exists())

    def test_partial_result(self):
        self.data["prompts"]["fullbody"]["en"] = "Fail this view"
        self.file.write_text(json.dumps(self.data), encoding="utf-8")
        original = self.cli.read_text()
        self.cli.write_text(original.replace("Image.new", "if 'Fail this view' in sys.argv: raise SystemExit(1)\nImage.new"))
        cmd = ["--prompts", self.file, "--generate", "--yes", "--views"]
        self.assertEqual(self.call(*cmd, "fullbody", ok=False), 1)
        self.assertEqual(self.call(*cmd, "portrait,fullbody", ok=False), 3)
        self.assertTrue((self.path/"runninghub__portrait.png").exists())
        self.assertFalse((self.path/"runninghub__fullbody.png").exists())

    def test_read_only(self):
        before = self.file.read_bytes()
        for args in (self.cmd, self.cmd + ["--yes"]):
            self.call(*args, answer="yes\n")
            self.assertEqual((self.path/"sent").read_text(), "Reviewed portrait")
            self.assertEqual(self.file.read_bytes(), before)
        image = self.path/"runninghub__portrait.png"
        previous = image.read_bytes()
        for body in ("pass", "raise SystemExit(1)", "import sys;open(sys.argv[-1],'wb').write(b'bad')"):
            self.cli.write_text(body)
            self.call(*self.cmd, answer="y\n", ok=False)
            self.assertEqual(image.read_bytes(), previous)


if __name__ == "__main__":
    unittest.main()
