import os
import re
from pathlib import Path
from urllib.parse import unquote

from all import RunnableTests

REPO_ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "node_modules", "Beta", "__pycache__"}

# [text](target)  or  ![alt](target)
LINK_RE = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]*)\)")
# [text](target]  - closed with the wrong bracket
MALFORMED_RE = re.compile(r"!?\[[^\]\n]*\]\([^)\]\n]*\]")
HTML_IMG_RE = re.compile(r"""<img\b[^>]*\bsrc\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
TITLE_RE = re.compile(r"""\s+(".*"|'.*')\s*$""")
EXTERNAL_RE = re.compile(r"^([a-z][a-z0-9+.-]*:|#|//)", re.IGNORECASE)


def markdown_files():
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.lower().endswith(".md"):
                yield Path(dirpath) / name


def check_target(md_file: Path, target: str):
    """Return an error message for a local link target, or None if it is fine."""
    target = target.strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    else:
        target = TITLE_RE.sub("", target)
        if " " in target:
            return f"space in path (use %20 or rename the file): {target}"

    if not target or EXTERNAL_RE.match(target):
        return None

    target = unquote(target.split("#", 1)[0].split("?", 1)[0])
    if not target:
        return None

    current = REPO_ROOT if target.startswith("/") else md_file.parent
    for part in target.strip("/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            current = current.parent
            continue
        names = os.listdir(current) if current.is_dir() else []
        if part in names:
            current = current / part
            continue
        # Exists on Windows but GitHub (case sensitive) would not find it
        for name in names:
            if name.lower() == part.lower():
                return f"case mismatch: '{part}' is really '{name}' in {target}"
        return f"file not found: {target}"
    return None


class MarkdownLinkTests(RunnableTests):

    def test_markdown_local_links_and_images(self):
        """Local links/images must exist with exact case, with no spaces, so they work on GitHub"""
        failures = []
        for md_file in markdown_files():
            rel = md_file.relative_to(REPO_ROOT)
            in_fence = False
            for line_no, line in enumerate(md_file.read_text(encoding="utf-8").splitlines(), 1):
                if line.lstrip().startswith(("```", "~~~")):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue

                for m in MALFORMED_RE.finditer(line):
                    failures.append(f"{rel}:{line_no}  malformed link (closed with ']' instead of ')'): {m.group(0)}")

                targets = [m.group(1) for m in LINK_RE.finditer(line)]
                targets += HTML_IMG_RE.findall(line)
                for target in targets:
                    error = check_target(md_file, target)
                    if error:
                        failures.append(f"{rel}:{line_no}  {error}")

        if failures:
            self.fail("\n" + "\n".join(failures))
