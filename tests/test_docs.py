"""The docs must not drift from the code: every command shown in the README and in the workflows
must parse with the real command-line parser, and every file the README links to must exist."""

import re
import shlex
from pathlib import Path

import pytest

from stopwatch.cli import build_parser

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _readme_commands():
    """Commands in fenced code blocks and in `inline code`."""
    for block in re.findall(r"```(?:bash)?\n(.*?)```", README, flags=re.DOTALL):
        for line in block.splitlines():
            m = re.match(r"\s*python -m stopwatch (.*)", line)
            if m:
                yield m.group(1)
    yield from re.findall(r"`python -m stopwatch ([^`]+)`", README)


def _workflow_commands():
    for f in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for line in f.read_text(encoding="utf-8").splitlines():
            m = re.search(r"python -m stopwatch (.*)", line)
            if m and not line.lstrip().startswith("#"):
                yield m.group(1).replace('"$MAX_DAYS"', "15")


@pytest.mark.parametrize("cmd", sorted(set(_readme_commands()) | set(_workflow_commands())))
def test_documented_commands_parse(cmd):
    build_parser().parse_args(shlex.split(cmd, comments=True))


def test_there_are_documented_commands_at_all():
    assert len(set(_readme_commands())) >= 3 and len(set(_workflow_commands())) >= 1


def test_readme_links_point_at_real_files():
    for target in re.findall(r"\]\(([^)#\s]+)\)", README):
        if target.startswith(("http", "../../actions", "results/")):
            continue  # web links, GitHub's Actions pages, and files created by the first run
        assert (ROOT / target).exists(), target


def test_workflows_only_use_pinned_actions():
    for f in (ROOT / ".github" / "workflows").glob("*.yml"):
        for ref in re.findall(r"uses:\s*(\S+)", f.read_text(encoding="utf-8")):
            assert re.search(r"@[0-9a-f]{40}$", ref), f"{f.name}: {ref} is not pinned to a commit"
