#!/usr/bin/env python3
"""Build a teachme study guide from a content file and check it.

    python3 build_guide.py content.html guide.html --title "Nod" --subtitle "Written ..." \
        [--source REPO] [--note "What changed"] [--shots DIR]

content.html holds only the sections: each starts with <h2 id="...">Title</h2>.
The sidebar, progress tracking, styles and dark mode come from guide_template.html.
Add data-nolint to an <h2> to skip the per-section checks (quiz, code map).
Each build records a version in guide.history.json next to the guide: the --source repo's commit,
the --note, and which sections changed. Changed sections get a badge and a diff in the page.
--shots saves light and dark screenshots of the whole page in 2400px slices.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
from html.parser import HTMLParser

import versions

HERE = os.path.dirname(os.path.abspath(__file__))
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
OPTIONAL_END = {"li", "p", "td", "th", "tr", "dt", "dd", "option", "thead", "tbody"}
H2 = re.compile(r'<h2\s+id="([^"]+)"([^>]*)>(.*?)</h2>', re.S)
CHROME = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "chromium", "chromium-browser",
]


class TagChecker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        while self.stack and self.stack[-1] != tag and self.stack[-1] in OPTIONAL_END:
            self.stack.pop()
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append(f"unbalanced tag: </{tag}> without a matching open tag")

    def finish(self):
        left = [t for t in self.stack if t not in OPTIONAL_END]
        return self.errors + [f"unbalanced tag: <{t}> never closed" for t in left]


def sections(body):
    found = []
    for match in H2.finditer(body):
        title = html.unescape(re.sub(r"<[^>]+>", "", match.group(3))).strip()
        found.append((match.group(1), title, "data-nolint" in match.group(2), match.start()))
    return found


def section_bodies(body, found):
    for i, (sid, _, nolint, start) in enumerate(found):
        stop = found[i + 1][3] if i + 1 < len(found) else len(body)
        yield sid, nolint, body[start:stop]


def lint(body, out_dir):
    warnings = []
    checker = TagChecker()
    checker.feed(body)
    warnings += checker.finish()
    for src in re.findall(r'<img[^>]+src="([^"]+)"', body):
        if not os.path.exists(os.path.join(out_dir, src)):
            warnings.append(f"missing image: {src}")
    for sid, nolint, text in section_bodies(body, sections(body)):
        if nolint:
            continue
        if 'class="box short"' not in text:
            warnings.append(f"section '{sid}' has no 'In short' box")
        if 'class="box ex"' not in text:
            warnings.append(f"section '{sid}' has no example box")
    quiz = re.search(r'<ol class="quiz">(.*?)</ol>', body, re.S)
    count = len(re.findall(r"<li>", quiz.group(1))) if quiz else 0
    if not 10 <= count <= 12:
        warnings.append(f"quiz has {count} questions, expected 10-12")
    return warnings


def snapshot(body, found):
    titles = {sid: name for sid, name, _, _ in found}
    return {sid: {"title": titles[sid], "lines": versions.text_lines(text)}
            for sid, _, text in section_bodies(body, found)}


def toc_item(sid, name, changed):
    cls = ' class="changed"' if sid in changed else ""
    return f'    <li{cls}><input type="checkbox" data-s="{sid}"><a href="#{sid}">{html.escape(name)}</a></li>'


def build(content_path, out_path, title, subtitle, source=None, note=None):
    with open(content_path) as f:
        body = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S)
    with open(os.path.join(HERE, "guide_template.html")) as f:
        template = f.read()
    found = sections(body)
    history = versions.record(os.path.splitext(out_path)[0] + ".history.json", snapshot(body, found), source, note)
    changed = versions.latest_ids(history)
    toc = "\n".join(toc_item(sid, name, changed) for sid, name, _, _ in found)
    stem = os.path.splitext(os.path.basename(out_path))[0]
    key = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-") + "-progress"
    fills = {
        "{{TOC}}": toc, "{{SECTION_COUNT}}": str(len(found)), "{{STORAGE_KEY}}": key,
        "{{TITLE}}": html.escape(title), "{{SUBTITLE}}": subtitle,
        "{{VERSION}}": str(history["versions"][-1]["version"]),
        "{{VERSION_INFO}}": versions.version_line(history),
        "{{CHANGES}}": versions.changes_box(history, {sid: name for sid, name, _, _ in found}),
        "{{CHANGES_JSON}}": json.dumps(versions.changed_map(history)),
        "{{BODY}}": versions.mark_sections(body, history),
    }
    page = re.sub(r"\{\{[A-Z_]+\}\}", lambda m: fills[m.group(0)], template)
    with open(out_path, "w") as f:
        f.write(page)
    return lint(body, os.path.dirname(os.path.abspath(out_path)))


def find_chrome():
    for candidate in CHROME:
        path = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        if path and os.path.exists(path):
            return path
    return None


def page_height(dom):
    match = re.search(r'data-page-height="(\d+)"', dom)
    return int(match.group(1)) if match else None


def slice_offsets(height, slice_h):
    return list(range(0, height, slice_h))


def chrome_run(chrome, *args):
    return subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                           "--virtual-time-budget=3000", *args], capture_output=True, text=True)


def screenshots(out_path, shots_dir, slice_h=2400):
    """Chrome does not repaint after a scroll or a #fragment, so each slice shifts the content up instead."""
    chrome = find_chrome()
    if not chrome:
        print("no Chrome found, skipping screenshots")
        return []
    os.makedirs(shots_dir, exist_ok=True)
    url = "file://" + os.path.abspath(out_path)
    height = page_height(chrome_run(chrome, f"--window-size=1400,{slice_h}", "--dump-dom", url).stdout) or slice_h
    made = []
    for mode, scheme in (("light", 1), ("dark", 0)):
        for i, top in enumerate(slice_offsets(height, slice_h)):
            path = os.path.join(shots_dir, f"{mode}-{i + 1}.png")
            chrome_run(chrome, f"--window-size=1400,{slice_h}", f"--blink-settings=preferredColorScheme={scheme}",
                       f"--screenshot={path}", f"{url}?top={top}")
            made.append(path)
    return made


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("content")
    parser.add_argument("out")
    parser.add_argument("--title", required=True)
    parser.add_argument("--subtitle", default="")
    parser.add_argument("--source", help="git repo the guide explains; its commit is recorded")
    parser.add_argument("--note", help="one line on what changed in this version")
    parser.add_argument("--shots", help="folder for light and dark screenshots")
    args = parser.parse_args()
    warnings = build(args.content, args.out, args.title, args.subtitle, args.source, args.note)
    for warning in warnings:
        print("WARN", warning)
    print(f"built {args.out}, {len(warnings)} warnings")
    if args.shots:
        for path in screenshots(args.out, args.shots):
            print("shot", path)


if __name__ == "__main__":
    main()
