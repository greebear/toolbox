"""离线检查各语言教程的导航、示例和文件引用。"""

import re
import unittest
from xml.etree import ElementTree
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ("", ".en")
TOOLS = sorted(path.parent.name for path in ROOT.glob("*/GUIDE.md") if not path.parent.name.startswith("."))
GUIDES = ["README", "CONTRIBUTING", "LESSONS", "CODE_STANDARDS"] + [
    f"{tool}/{name}" for tool in TOOLS for name in ("README", "GUIDE")
]


def versions(guide):
    """根据文档名返回各语言的路径，简体中文版排在第一位。"""
    return [ROOT / (guide + suffix + ".md") for suffix in LOCALES]


def examples(path):
    """提取文档中的命令与配置示例，保留原始内容以识别翻译偏差。"""
    content = path.read_text(encoding="utf-8")
    return re.findall(r"^```(sh|ini)\n(.*?)^```$", content, re.M | re.S)


class DocsTest(unittest.TestCase):
    def test_catalog(self):
        """检查每个工具的图文行、放大入口和语言，首页标志保持通用。"""
        art = " ".join(ElementTree.parse(ROOT / "assets/toolbox.svg").getroot().itertext())
        for page, suffix in zip(versions("README"), LOCALES):
            text = page.read_text(encoding="utf-8")
            for tool in TOOLS:
                with self.subTest(page=page.name, tool=tool):
                    self.assertNotRegex(art, rf"(?<![a-z0-9-]){re.escape(tool)}(?![a-z0-9-])")
                    target = f"({tool}/README{suffix}.md)"
                    rows = [row for row in re.findall(r"<tr>(.*?)</tr>", text, re.S) if target in row]
                    self.assertEqual(len(rows), 1)
                    self.assertIn(f"]({tool}/GUIDE{suffix}.md#agent)", rows[0])
                    self.assertRegex(
                        rows[0], r"\[!\[[^]]+\]\(assets/[^)]+\.(?:gif|webp)\)\]" + re.escape(target)
                    )

    def test_default_language(self):
        """检查默认文档使用中文，英文切换后仍指向同语言的指南。"""
        for guide in GUIDES:
            chinese, english = versions(guide)
            for page, label in ((chinese, "简体中文"), (english, "English")):
                with self.subTest(page=page):
                    text = page.read_text(encoding="utf-8")
                    self.assertIn(f"**{label}**", text)
                    links = re.findall(r"\]\(([^)#]+\.md)(?:#[^)]*)?\)", text)
                    for link in links:
                        if Path(link).stem.split(".")[0] != Path(guide).name or "/" in link:
                            self.assertEqual(link.endswith(".en.md"), page == english, link)

    def test_language_switcher(self):
        """逐页确认可以直接切换至其余语言的同一篇文档。"""
        for guide in GUIDES:
            for page in versions(guide):
                with self.subTest(page=page.name):
                    text = page.read_text(encoding="utf-8")
                    for other in versions(guide):
                        if page != other:
                            self.assertIn(f"]({other.name})", text)

    def test_readme_overview(self):
        """检查概览能直接进入指南，正文有设计说明和可点击的源码入口。"""
        for guide in GUIDES:
            if not guide.endswith("README"):
                continue
            for page in versions(guide):
                with self.subTest(page=page):
                    text = page.read_text(encoding="utf-8")
                    intro, _, details = text.partition("\n## ")
                    self.assertIn("#agent", intro)
                    self.assertIn("GUIDE", intro)
                    self.assertRegex(intro, r"!\[[^]]+\]\([^)]+\.(?:svg|png|gif|webp)\)")
                    self.assertIn("```text", details)
                    self.assertRegex(details, r"\]\((?!https?://)[^)]+\)")

    def test_illustrations(self):
        """核对静态素材、终端演示及其语言，防止链接指向错误格式。"""
        formats = {".gif": b"GIF89a", ".png": b"\x89PNG\r\n\x1a\n", ".webp": b"RIFF"}
        for guide in GUIDES:
            if not guide.endswith("README"):
                continue
            for page, lang in zip(versions(guide), LOCALES):
                text = page.read_text(encoding="utf-8")
                if guide == "codex-suggest/README":
                    self.assertIn(f"](../assets/codex-suggest-demo{lang}.gif)", text)
                if guide == "git-identity/README":
                    self.assertIn("](../assets/git-identity-demo.gif)", text)
                for link in re.findall(r"!\[[^]]*\]\(([^)]+)\)", text):
                    path = page.parent / link
                    if path.suffix in formats:
                        with path.open("rb") as resource:
                            self.assertTrue(resource.read(12).startswith(formats[path.suffix]), link)
                            if guide == "README" and path.suffix == ".gif":
                                data = resource.read()
                                self.assertIn(b"NETSCAPE2.0\x03\x01\x00\x00", data, link)
                                self.assertGreater(data.count(b"\x21\xf9\x04"), 1, link)

    def test_agent_scope_tour(self):
        """中英文共用无字幕的循环演示，项目页提供三张可放大的真实界面截图。"""
        for lang in LOCALES:
            catalog = (ROOT / f"README{lang}.md").read_text()
            article = (ROOT / f"agent-scope/README{lang}.md").read_text()
            demo = "assets/agent-scope-preview.webp"
            self.assertIn(demo, catalog)
            self.assertIn(demo, article)
            data = (ROOT / demo).read_bytes()
            self.assertIn(b"ANIM", data)
            self.assertEqual(data.split(b"ANIM", 1)[1][8:10], b"\0\0")
            self.assertGreater(data.count(b"ANMF"), 30)
            for scene in ("overview", "issues", "context"):
                asset = f"../assets/agent-scope-{scene}.webp"
                self.assertIn(f"]({asset})]({asset})", article)

    def test_vector_assets(self):
        """确保所有 SVG 可以缩放，不嵌入脚本或外部图片。"""
        for path in (ROOT / "assets").glob("*.svg"):
            svg = ElementTree.parse(path).getroot()
            self.assertIn("viewBox", svg.attrib)
            self.assertIsNone(svg.find(".//{*}script"))
            self.assertIsNone(svg.find(".//{*}image"))

    def test_examples_match(self):
        """验证每组教程都有可复制的示例，并且所有翻译里的命令一致。"""
        for guide in GUIDES:
            source, *translations = versions(guide)
            self.assertTrue(examples(source), guide)
            for path in translations:
                with self.subTest(path=path):
                    self.assertEqual(examples(source), examples(path))

    def test_local_links(self):
        """检查指南内的相对链接，拒绝不存在或越出仓库的目标。"""
        for guide in GUIDES:
            for path in versions(guide):
                text = path.read_text(encoding="utf-8")
                for link in re.findall(r"\]\(([^)]+)\)", text):
                    if link.startswith(("https://", "#")):
                        continue
                    dest = (path.parent / link.split("#")[0]).resolve()
                    self.assertIn(ROOT, dest.parents, link)
                    self.assertTrue(dest.exists(), f"{path.name} -> {link}")
                    if "#" in link:
                        anchor = link.split("#")[1]
                        self.assertIn(f'<a name="{anchor}"></a>', dest.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
