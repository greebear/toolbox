"""离线检查各语言教程的导航、示例和文件引用。"""
import re
import unittest
from xml.etree import ElementTree
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ("", ".en")
TOOLS = sorted(path.parent.name for path in ROOT.glob("*/GUIDE.md") if not path.parent.name.startswith("."))
GUIDES = ["README", "CONTRIBUTING"] + [f"{tool}/{name}" for tool in TOOLS for name in ("README", "GUIDE")]


def versions(guide):
    """根据文档名返回各语言的路径，简体中文版排在第一位。"""
    return [ROOT / (guide + suffix + ".md") for suffix in LOCALES]


def examples(path):
    """提取文档中的命令与配置示例，保留原始内容以识别翻译偏差。"""
    content = path.read_text(encoding="utf-8")
    return re.findall(r"^```(sh|ini)\n(.*?)^```$", content, re.M | re.S)


class DocsTest(unittest.TestCase):
    def test_catalog(self):
        """确认工具仅在首页清单中列出，品牌插图不依赖现有工具名称。"""
        art = " ".join(ElementTree.parse(ROOT / "assets/toolbox.svg").getroot().itertext())
        for page, suffix in zip(versions("README"), LOCALES):
            text = page.read_text(encoding="utf-8")
            for tool in TOOLS:
                with self.subTest(page=page.name, tool=tool):
                    self.assertNotRegex(art, rf"(?<![a-z0-9-]){re.escape(tool)}(?![a-z0-9-])")
                    rows = [line for line in text.splitlines() if f"]({tool}/README{suffix}.md)" in line]
                    self.assertEqual(len(rows), 1)
                    self.assertIn(f"]({tool}/GUIDE{suffix}.md#agent)", rows[0])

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
                    self.assertIn(".svg)", intro)
                    self.assertIn("```text", details)
                    self.assertRegex(details, r"\]\((?!https?://)[^)]+\)")

    def test_illustrations(self):
        """确认中英文概览使用自包含且能缩放的 SVG 插图。"""
        for guide in GUIDES:
            if not guide.endswith("README"):
                continue
            for page in versions(guide):
                sources = re.findall(r"!\[[^]]*\]\(([^)]+\.svg)\)", page.read_text(encoding="utf-8"))
                self.assertTrue(sources, page)
                for source in sources:
                    svg = ElementTree.parse(page.parent / source).getroot()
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
