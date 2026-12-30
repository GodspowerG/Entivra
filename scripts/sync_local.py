"""Update a clean Entivra main checkout while preserving a local backup ref."""
from datetime import datetime, timezone
import re
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def sync():
    remote = git("remote", "get-url", "origin")
    if not re.fullmatch(r"(https://github\.com/|git@github\.com:)GodspowerG/Entivra(\.git)?/?", remote, re.I):
        raise SystemExit("Stopped. Expected GodspowerG/Entivra as origin.")
    if git("branch", "--show-current") != "main":
        raise SystemExit("Stopped. Open the main branch first.")
    if git("status", "--porcelain", "--untracked-files=all"):
        raise SystemExit("Stopped. Review and save local changes first. Keep .env private.")
    git("fetch", "origin", "main")
    target = git("rev-parse", "FETCH_HEAD")
    current = git("rev-parse", "HEAD")
    if current == target:
        print("Already up to date.")
        return
    if git("merge-base", current, target) != current:
        raise SystemExit("Stopped. Local commits need review before updating.")
    backup = datetime.now(timezone.utc).strftime("backup/entivra-%Y%m%d-%H%M%S")
    git("branch", backup, current)
    print("Saved the previous commit on", backup)
    git("merge", "--ff-only", "--no-overwrite-ignore", target)
    print("Updated main to", git("rev-parse", "--short", "HEAD"))


if __name__ == "__main__":
    sync()
