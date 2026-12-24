"""Checks on the GitHub Actions workflows that a test run can catch.

The publish job trusts a tag only if the suite already passed on that commit.
`ci.yml` also runs on pull requests, so the gate must count main-branch push
runs alone, or a commit that was green only on a PR branch could be released.
"""

import shlex
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


def _tag_gate() -> str:
    """The shell script of the publish step that checks the tagged commit."""
    jobs = yaml.safe_load((WORKFLOWS / "publish.yml").read_text(encoding="utf-8"))["jobs"]
    for job in jobs.values():
        for step in job.get("steps", []):
            if step.get("name") == "tests passed on the tagged commit":
                return step["run"]
    raise AssertionError("publish.yml has no 'tests passed on the tagged commit' step")


def _gh_run_list(script: str) -> list[str]:
    """The arguments of the one `gh run list` command, continuations joined.

    Checked as one shell command, not as substrings of the script: a flag on its
    own line or in a comment would not reach `gh`.
    """
    joined = script.replace("\\\n", " ")
    commands = [line for line in joined.splitlines()
                if "gh run list" in line and not line.lstrip().startswith("#")]
    assert len(commands) == 1, commands
    return shlex.split(commands[0])


def test_the_tag_gate_counts_only_green_pushes_to_main():
    args = _gh_run_list(_tag_gate())
    assert args[args.index("--commit") + 1] == "${{ github.sha }}"
    for flag, value in (("--workflow", "ci.yml"), ("--status", "success"),
                        ("--event", "push"), ("--branch", "main")):
        assert args[args.index(flag) + 1] == value, flag


def test_a_flag_on_its_own_line_is_not_part_of_the_command():
    """The helper must reject what broke the gate before: a flag cut off from
    `gh run list` by a missing backslash."""
    args = _gh_run_list("n=$(gh run list --status success\n  --event push --branch main)")
    assert "--event" not in args


def test_the_sha_tag_names_the_commit_that_was_built():
    """`type=sha` reads github.sha. Under workflow_run that is main's latest
    commit, which may be newer than the tested commit the job checks out."""
    steps = yaml.safe_load((WORKFLOWS / "publish.yml").read_text(encoding="utf-8"))["jobs"]["publish"]["steps"]
    ids = [s.get("id") for s in steps]
    checkout = next(i for i, s in enumerate(steps) if "checkout" in s.get("uses", ""))
    assert checkout < ids.index("commit") < ids.index("meta")
    assert "git rev-parse --short=7 HEAD" in steps[ids.index("commit")]["run"]
    meta = steps[ids.index("meta")]["with"]
    assert "revision=${{ steps.commit.outputs.full }}" in meta["labels"]
    tags = meta["tags"]
    assert "sha-${{ steps.commit.outputs.short }}" in tags and "type=sha" not in tags


def test_a_red_tests_run_does_not_cancel_a_running_publish() -> None:
    """Every `tests` run on main starts this workflow, even one that will publish nothing."""
    workflow = yaml.safe_load((WORKFLOWS / "publish.yml").read_text(encoding="utf-8"))
    rule = workflow["concurrency"]["cancel-in-progress"]
    assert "workflow_run.conclusion == 'success'" in rule
    assert "workflow_run.event == 'push'" in rule
