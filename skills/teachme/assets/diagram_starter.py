#!/usr/bin/env python3
"""Starter for a guide's diagrams. Copy to docs/study/diagrams/make_diagrams.py,
copy diagrams.py next to it, edit, and run: python3 make_diagrams.py
Fix every WARN line, then look at each PNG once.
"""
from diagrams import Diagram, sequence_diagram, save_all


def big_picture():
    d = Diagram(1000, 420, "Big picture")
    d.box("client", 40, 80, 180, 56, "**App", "accent", "pill")
    d.box("server", 320, 70, 240, 76, "**Server\npolicy · storage", "server")
    d.box("db", 660, 60, 200, 96, "**Database", "muted", "db")
    d.box("worker", 320, 260, 240, 60, "Worker", "server")
    d.arrow("client", "server", "request")
    d.arrow("server", "db", "save")
    d.arrow("db", "worker", "job", start=(760, 156), via=[(760, 290)], end=(560, 290))
    return d


def decision():
    d = Diagram(900, 400, "How one request is decided")
    d.box("ask", 40, 150, 200, 60, "**Request arrives", "accent")
    d.box("check", 320, 130, 200, 100, "Allowed?", "default", "diamond")
    d.box("run", 620, 60, 200, 60, "**Runs", "go")
    d.box("stop", 620, 240, 200, 60, "**Asks the user", "warn")
    d.arrow("ask", "check")
    d.arrow("check", "run", "yes", start=(420, 130), via=[(420, 90)], end=(620, 90))
    d.arrow("check", "stop", "no", start=(420, 230), via=[(420, 270)], end=(620, 270))
    return d


def flow():
    return sequence_diagram(
        "One request, end to end",
        [("user", "User", "accent"), ("server", "Server", "server"), ("db", "Database", "muted")],
        [("user", "server", "send"), ("server", "db", "save"), ("db", "server", "ok", "back"),
         ("server", "user", "reply", "back")])


if __name__ == "__main__":
    save_all({"big-picture": big_picture(), "decision": decision(), "flow": flow()}, __file__)
