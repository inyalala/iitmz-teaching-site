"""Automated HTML, link, ID uniqueness, and prose integrity checks."""

from collections import Counter
from pathlib import Path
import re
import unittest
from urllib.parse import unquote


REPO_ROOT = Path(__file__).resolve().parents[1]
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)
H1_OPEN_RE = re.compile(r"<h1\b", re.IGNORECASE)
DETAILS_OPEN_RE = re.compile(r"<details\b", re.IGNORECASE)
DETAILS_CLOSE_RE = re.compile(r"</details>", re.IGNORECASE)
SCRIPT_OPEN_RE = re.compile(r"<script\b", re.IGNORECASE)
SCRIPT_CLOSE_RE = re.compile(r"</script>", re.IGNORECASE)
ATTR_RE = re.compile(r"""(?:href|src)=["']([^"']+)["']""", re.IGNORECASE)
ID_RE = re.compile(r"""\bid=["']([^"']+)["']""")
STRIP_CODE_RE = re.compile(
    r"<pre\b.*?</pre>|<code\b.*?</code>|<script\b.*?</script>|<style\b.*?</style>",
    re.IGNORECASE | re.DOTALL,
)
LATEX_DOLLAR_RE = re.compile(r"\$(?:\\[A-Za-z]+|[A-Za-z_\\][^\n$<]{0,80})\$")


class TestPortalHtmlIntegrity(unittest.TestCase):
    """Verify structural HTML invariants, unique IDs, links, and prose."""

    def test_all_html_pages_structure_links_and_prose(self) -> None:
        html_files = sorted(REPO_ROOT.rglob("*.html"))
        self.assertGreaterEqual(len(html_files), 34)

        checked_links = 0
        for html_path in html_files:
            rel_path = html_path.relative_to(REPO_ROOT).as_posix()
            text = html_path.read_text(encoding="utf-8")

            titles = TITLE_RE.findall(text)
            self.assertEqual(
                len(titles), 1, f"{rel_path}: expected 1 <title>, found {len(titles)}"
            )
            self.assertTrue(
                titles[0].strip(), f"{rel_path}: <title> text must not be empty"
            )

            h1_count = len(H1_OPEN_RE.findall(text))
            self.assertEqual(
                h1_count, 1, f"{rel_path}: expected 1 <h1>, found {h1_count}"
            )

            details_open = len(DETAILS_OPEN_RE.findall(text))
            details_close = len(DETAILS_CLOSE_RE.findall(text))
            self.assertEqual(
                details_open,
                details_close,
                f"{rel_path}: unbalanced <details> ({details_open} vs {details_close})",
            )

            script_open = len(SCRIPT_OPEN_RE.findall(text))
            script_close = len(SCRIPT_CLOSE_RE.findall(text))
            self.assertEqual(
                script_open,
                script_close,
                f"{rel_path}: unbalanced <script> ({script_open} vs {script_close})",
            )

            ids = ID_RE.findall(text)
            dup_ids = {k: v for k, v in Counter(ids).items() if v > 1}
            self.assertEqual(
                dup_ids, {}, f"{rel_path}: duplicate HTML id attributes: {dup_ids}"
            )

            self.assertNotIn("\u2014", text, f"{rel_path}: Unicode em-dash found")
            self.assertNotIn("&mdash;", text, f"{rel_path}: &mdash; entity found")
            self.assertNotIn("&#8212;", text, f"{rel_path}: &#8212; entity found")

            prose_only = STRIP_CODE_RE.sub("", text)
            latex_hits = LATEX_DOLLAR_RE.findall(prose_only)
            self.assertEqual(
                latex_hits,
                [],
                f"{rel_path}: literal LaTeX $...$ math found in HTML prose: {latex_hits}",
            )

            for raw_ref in ATTR_RE.findall(text):
                if raw_ref.startswith(("http://", "https://", "mailto:", "tel:", "javascript:", "data:", "#")):
                    continue
                clean_ref = unquote(raw_ref.split("#", 1)[0].split("?", 1)[0])
                if not clean_ref:
                    continue
                target = (html_path.parent / clean_ref).resolve()
                self.assertTrue(
                    target.exists(),
                    f"{rel_path}: broken local reference '{raw_ref}' -> {target}",
                )
                checked_links += 1

        self.assertGreater(checked_links, 500)

    def test_local_ipynb_links_force_download(self) -> None:
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        anchor_re = re.compile(r"<a\b[^>]*>", re.IGNORECASE | re.DOTALL)
        href_re = re.compile(r"""href\s*=\s*(['"])([^'"]+)\1""", re.IGNORECASE)
        download_re = re.compile(r"\bdownload(?:\s*=|\b)", re.IGNORECASE)
        checked = 0
        for html_path in sorted(root.rglob("*.html")):
            if "node_modules" in html_path.parts:
                continue
            text = html_path.read_text(encoding="utf-8", errors="replace")
            for tag in anchor_re.findall(text):
                m = href_re.search(tag)
                if not m:
                    continue
                href = m.group(2)
                if href.startswith(("http://", "https://", "mailto:", "#", "javascript:", "data:")):
                    continue
                clean_href = href.split("#", 1)[0].split("?", 1)[0].lower()
                if clean_href.endswith(".ipynb"):
                    checked += 1
                    self.assertIsNotNone(
                        download_re.search(tag),
                        f"{html_path.relative_to(root)}: local .ipynb link missing download attr: {tag}",
                    )
        self.assertGreater(checked, 100)

    def test_no_raw_ascii_math_in_prose(self) -> None:
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        strip_re = re.compile(r"<(script|style|pre)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
        attr_re = re.compile(r"""(?:data-search|title|alt|aria-label|content|href|id|class)\s*=\s*(['"]).*?\1""", re.IGNORECASE | re.DOTALL)
        caret_re = re.compile(r"[A-Za-z0-9\)]\^[A-Za-z0-9\(]")
        log_re = re.compile(r"\blog_[0-9a-z]\b")
        asymp_re = re.compile(r"\b(?:Theta|Omega)\(")
        for html_path in sorted(root.rglob("*.html")):
            if "node_modules" in html_path.parts:
                continue
            text = html_path.read_text(encoding="utf-8", errors="replace")
            cleaned = strip_re.sub(" ", text)
            cleaned = attr_re.sub(" ", cleaned)
            rel = html_path.relative_to(root)
            self.assertIsNone(caret_re.search(cleaned), f"{rel}: raw ASCII caret math found: {caret_re.search(cleaned)}")
            self.assertIsNone(log_re.search(cleaned), f"{rel}: raw ASCII log_ base found: {log_re.search(cleaned)}")
            self.assertIsNone(asymp_re.search(cleaned), f"{rel}: raw ASCII Theta/Omega found: {asymp_re.search(cleaned)}")

    def test_question_bank_depth_and_counts(self) -> None:
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        for rel, min_total, min_panel in [
            ("courses/z5007/question-bank/index.html", 75, 5),
            ("courses/dm-scale/question-bank/index.html", 60, 4),
            ("courses/z2004/question-bank/index.html", 66, 1),
            ("courses/z5008/question-bank/index.html", 68, 1),
        ]:
            text = (root / rel).read_text(encoding="utf-8")
            q_count = len(re.findall(r'<div class="q-item"', text))
            self.assertGreaterEqual(q_count, min_total, f"{rel}: expected >= {min_total} questions, got {q_count}")
            panels = re.split(r'<div class="qs-panel[^"]*"', text)[1:]
            self.assertGreaterEqual(len(panels), 15, f"{rel}: expected >= 15 tier panels")
            for idx, panel in enumerate(panels):
                cnt = len(re.findall(r'<div class="q-item"', panel))
                self.assertGreaterEqual(cnt, min_panel, f"{rel} panel {idx}: expected >= {min_panel} questions, got {cnt}")


if __name__ == "__main__":
    unittest.main()
