"""Version history for a study guide: which source commit it was built from, and what changed in each version.

The history lives next to the guide as <name>.history.json. A new version starts when a section's text
changes, a section is added or removed, or the source repo moved to a new commit.
"""
import datetime
import difflib
import html
import json
import os
import re
import subprocess

BLOCK = re.compile(r"</?(?:p|li|div|tr|h[1-6]|ul|ol|table|thead|tbody|figure|figcaption|details|summary|pre|br)\b[^>]*>", re.I)
CELL = re.compile(r"</t[dh]>", re.I)
GITHUB = re.compile(r"github\.com[:/]([^/]+)/(.+?)(?:\.git)?$")


def text_lines(fragment):
    text = CELL.sub(" | ", BLOCK.sub("\n", fragment))
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    lines = (re.sub(r"\s+", " ", line).strip(" |") for line in text.split("\n"))
    return [line for line in lines if line]


def source_info(repo):
    if not repo:
        return None
    def git(*args):
        result = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
        return result.stdout.strip() if result.returncode == 0 else None
    return {"commit": git("rev-parse", "HEAD"), "remote": git("remote", "get-url", "origin")}


def github_base(remote):
    match = GITHUB.search(remote or "")
    return f"https://github.com/{match.group(1)}/{match.group(2)}" if match else None


def load(path):
    if not os.path.exists(path):
        return {"versions": [], "sections": {}}
    with open(path) as f:
        return json.load(f)


def save(path, history):
    with open(path, "w") as f:
        json.dump(history, f, indent=1)


def diff(old, new):
    return [[line[0], line[1:]] for line in difflib.unified_diff(old, new, lineterm="", n=0)
            if line[:1] in "+-" and not line.startswith(("+++", "---"))]


def next_version(history, snapshot, source, note, today):
    last = history["versions"][-1] if history["versions"] else None
    previous = history["sections"]
    source = source or ({"commit": last.get("commit"), "remote": last.get("remote")} if last else {})
    changed = [sid for sid in snapshot if sid in previous and previous[sid]["lines"] != snapshot[sid]["lines"]]
    new = [sid for sid in snapshot if sid not in previous] if last else []
    removed = [previous[sid]["title"] for sid in previous if sid not in snapshot]
    moved = last and source.get("commit") != last.get("commit")
    if last and not (changed or new or removed or moved):
        return None
    return {
        "version": len(history["versions"]) + 1, "date": today, "note": note or "",
        "commit": source.get("commit"), "remote": source.get("remote"),
        "changed": changed, "new": new, "removed": removed,
        "diffs": {sid: diff(previous[sid]["lines"], snapshot[sid]["lines"]) for sid in changed},
    }


def record(history_path, snapshot, source_repo=None, note=None, today=None):
    history = load(history_path)
    today = today or datetime.date.today().isoformat()
    version = next_version(history, snapshot, source_info(source_repo), note, today)
    if version:
        history["versions"].append(version)
        history["sections"] = snapshot
        save(history_path, history)
    return history


def short(sha):
    return f"<code>{sha[:8]}</code>" if sha else ""


def version_line(history):
    last = history["versions"][-1]
    base = github_base(last.get("remote"))
    sha = short(last.get("commit"))
    if sha and base:
        sha = f'<a href="{base}/commit/{last["commit"]}">{sha}</a>'
    source = f" · built from {sha}" if sha else ""
    return f'<p class="ver">Version {last["version"]} · updated {last["date"]}{source}</p>'


def code_range(prev, version):
    old, new = prev.get("commit") if prev else None, version.get("commit")
    if not new or old == new:
        return "same code"
    if not old:
        return f"code at {short(new)}"
    base = github_base(version.get("remote"))
    label = f"{short(old)}…{short(new)}"
    return f'code <a href="{base}/compare/{old}...{new}">{label}</a>' if base else f"code {label}"


def links(ids, titles):
    return ", ".join(f'<a href="#{sid}">{html.escape(titles.get(sid, sid))}</a>' for sid in ids)


def change_item(prev, version, titles):
    parts = [f'<b>v{version["version"]}</b> · {version["date"]}', code_range(prev, version)]
    if not prev:
        parts.append("first version")
    if version["note"]:
        parts.append(html.escape(version["note"]))
    if version["changed"]:
        parts.append("Updated: " + links(version["changed"], titles))
    if version["new"]:
        parts.append("New: " + links(version["new"], titles))
    if version["removed"]:
        parts.append("Removed: " + ", ".join(html.escape(t) for t in version["removed"]))
    return "<li>" + " · ".join(parts) + "</li>"


def changes_box(history, titles):
    versions = history["versions"]
    if len(versions) < 2:
        return ""
    items = [change_item(versions[i - 1] if i else None, v, titles) for i, v in enumerate(versions)]
    return ('<details class="box changes" open><summary>What changed in this guide</summary><ul>'
            + "".join(reversed(items)) + "</ul></details>")


def changed_map(history):
    return {str(v["version"]): v["changed"] + v["new"] for v in history["versions"][1:]}


def latest_change(history, sid):
    for v in reversed(history["versions"][1:]):
        if sid in v["changed"]:
            return "updated", v["version"]
        if sid in v["new"]:
            return "new", v["version"]
    return None


def section_diff(history, sid):
    blocks = []
    for v in reversed(history["versions"]):
        lines = v["diffs"].get(sid)
        if lines:
            rows = "".join(f'<div class="{"del" if sign == "-" else "add"}">{html.escape(text)}</div>'
                           for sign, text in lines)
            blocks.append(f'<div class="ver-h">v{v["version"]} · {v["date"]}</div>{rows}')
    if not blocks:
        return ""
    return '<details class="diff"><summary>What changed in this section</summary>' + "".join(blocks) + "</details>"


def mark_sections(body, history):
    def mark(match):
        change = latest_change(history, match.group(1))
        if not change:
            return match.group(0)
        kind, number = change
        head = match.group(0)[:-5] + f' <span class="upd">{kind} in v{number}</span></h2>'
        return head + section_diff(history, match.group(1))
    return re.sub(r'<h2\s+id="([^"]+)"[^>]*>.*?</h2>', mark, body, flags=re.S)


def latest_ids(history):
    last = history["versions"][-1]
    return set(last["changed"] + last["new"]) if last["version"] > 1 else set()
