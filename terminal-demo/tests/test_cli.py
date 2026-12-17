"""从临时目录调用命令，验证文件边界和动图。"""

import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "bin/terminal-demo"


class TerminalDemo(unittest.TestCase):
    def test_render(self):
        """确认命令仅作展示，动图循环且重复执行不会覆盖文件。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "demo.yml"
            source.write_text(
                "steps:\n  - type: touch surprise\n  - key: Enter\n  - output: 完成\n  - focus: last\n    zoom: 1.4\n"
            )
            args = [CLI, "render", source.name]
            subprocess.run(args, cwd=root, check=True)
            data = (root / "demo.gif").read_bytes()
            self.assertTrue(data.startswith(b"GIF89a"))
            self.assertIn(b"NETSCAPE2.0\x03\x01\x00\x00", data)
            self.assertGreater(data.count(b"\x21\xf9\x04"), 2)
            self.assertFalse((root / "surprise").exists())
            self.assertNotEqual(subprocess.run(args, cwd=root, capture_output=True).returncode, 0)
            self.assertEqual((root / "demo.gif").read_bytes(), data)

    def test_reject(self):
        """验证错误配置不会生成半成品。"""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "bad.yaml").write_text("steps: [{focus: 4}]")
            result = subprocess.run(
                [CLI, "render", "bad.yaml", "-o", "out.gif"], cwd=tmp, capture_output=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"focus", result.stderr)
            self.assertFalse((Path(tmp) / "out.gif").exists())


if __name__ == "__main__":
    unittest.main()
