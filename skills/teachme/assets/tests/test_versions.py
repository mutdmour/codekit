import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from build_guide import build  # noqa: E402

QUIZ = '<h2 id="quiz" data-nolint>Quiz</h2><ol class="quiz">' + "<li>Q</li>" * 10 + "</ol>"


def section(sid, text):
    return (f'<h2 id="{sid}">Section {sid}</h2><div class="box short"><b>In short</b><ul><li>{text}</li></ul></div>'
            '<div class="box ex"><b>Example</b> one</div>')


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True).stdout.strip()


class Guide:
    def __init__(self, tmp):
        self.dir = tmp
        self.out = os.path.join(tmp, "guide.html")

    def build(self, body, **kwargs):
        content = os.path.join(self.dir, "content.html")
        with open(content, "w") as f:
            f.write(body)
        build(content, self.out, "My topic", "Written today", **kwargs)
        with open(self.out) as f:
            return f.read()

    def history(self):
        with open(os.path.join(self.dir, "guide.history.json")) as f:
            return json.load(f)


def make_repo(tmp, remote=None):
    repo = os.path.join(tmp, "src")
    os.makedirs(repo)
    git(repo, "init", "-q")
    git(repo, "-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "one")
    if remote:
        git(repo, "remote", "add", "origin", remote)
    return repo


def commit(repo):
    git(repo, "-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "more")
    return git(repo, "rev-parse", "HEAD")


class VersionTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.guide = Guide(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_first_build_is_version_1_without_change_marks(self):
        html = self.guide.build(section("s0", "alpha") + QUIZ)
        self.assertIn("Version 1", html)
        self.assertNotIn('class="upd"', html)
        self.assertEqual(len(self.guide.history()["versions"]), 1)

    def test_rebuilding_the_same_content_keeps_the_version(self):
        self.guide.build(section("s0", "alpha") + QUIZ)
        html = self.guide.build(section("s0", "alpha") + QUIZ)
        self.assertIn("Version 1", html)
        self.assertEqual(len(self.guide.history()["versions"]), 1)

    def test_changed_section_is_marked_with_its_diff(self):
        self.guide.build(section("s0", "alpha") + section("s1", "beta") + QUIZ)
        html = self.guide.build(section("s0", "alpha") + section("s1", "gamma") + QUIZ, note="Beta became gamma")
        self.assertIn("Version 2", html)
        self.assertIn("Beta became gamma", html)
        self.assertEqual(html.count('class="upd"'), 1)
        self.assertIn('<div class="del">beta</div>', html)
        self.assertIn('<div class="add">gamma</div>', html)
        self.assertIn('<li class="changed"><input type="checkbox" data-s="s1">', html)
        self.assertIn('"2": ["s1"]', html)

    def test_new_and_removed_sections_are_listed(self):
        self.guide.build(section("s0", "alpha") + section("s1", "beta") + QUIZ)
        html = self.guide.build(section("s0", "alpha") + section("s2", "delta") + QUIZ)
        self.assertIn('New: <a href="#s2">Section s2</a>', html)
        self.assertIn("Removed: Section s1", html)

    def test_older_diffs_stay_visible(self):
        self.guide.build(section("s0", "alpha") + QUIZ)
        self.guide.build(section("s0", "beta") + QUIZ)
        html = self.guide.build(section("s0", "gamma") + QUIZ)
        self.assertIn("Version 3", html)
        self.assertIn('<div class="del">alpha</div>', html)
        self.assertIn('<div class="del">beta</div>', html)

    def test_progress_key_comes_from_the_file_name_so_title_edits_keep_progress(self):
        html = self.guide.build(section("s0", "alpha") + QUIZ)
        self.assertIn("var key = 'guide-progress';", html)

    def test_source_commit_is_recorded_and_shown(self):
        repo = make_repo(self._tmp.name)
        html = self.guide.build(section("s0", "alpha") + QUIZ, source=repo)
        sha = git(repo, "rev-parse", "HEAD")
        self.assertEqual(self.guide.history()["versions"][0]["commit"], sha)
        self.assertIn(sha[:8], html)

    def test_new_source_commit_starts_a_version_with_the_range(self):
        repo = make_repo(self._tmp.name, remote="git@github.com:acme/widget.git")
        old = git(repo, "rev-parse", "HEAD")
        self.guide.build(section("s0", "alpha") + QUIZ, source=repo)
        new = commit(repo)
        html = self.guide.build(section("s0", "alpha") + QUIZ, source=repo)
        self.assertIn("Version 2", html)
        self.assertIn(f"https://github.com/acme/widget/compare/{old}...{new}", html)


if __name__ == "__main__":
    unittest.main()
