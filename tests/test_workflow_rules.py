"""Workflow files must stay narrow: few triggers, read-only tokens, pinned
actions, no secrets, no self-hosted runners."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
FIXTURES = Path(__file__).resolve().parent / "data" / "workflows"

ALLOWED_TRIGGERS = {"push", "pull_request"}
PINNED = re.compile(r"@[0-9a-f]{40}$")


def _triggers(doc):
    # YAML 1.1 reads the bare key "on" as the boolean True.
    value = doc.get("on", doc.get(True))
    if isinstance(value, str):
        return {value}
    if isinstance(value, list):
        return set(value)
    if isinstance(value, dict):
        return set(value)
    return set()


def _permissions_ok(value):
    """Only `contents: read` is allowed; other scopes may be set to none."""
    if not isinstance(value, dict) or value.get("contents") != "read":
        return False
    return all(v == "none" for k, v in value.items() if k != "contents")


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from _strings(key)
            yield from _strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from _strings(item)


def check_workflow(path):
    """Return the sorted set of problem codes found in one workflow file."""
    text = Path(path).read_text(encoding="utf-8")
    doc = yaml.safe_load(text)
    problems = set()

    if not _triggers(doc) or _triggers(doc) - ALLOWED_TRIGGERS:
        problems.add("trigger")
    if not _permissions_ok(doc.get("permissions")):
        problems.add("permissions-top")
    if "secrets." in text:
        problems.add("secrets")

    for job in (doc.get("jobs") or {}).values():
        if not _permissions_ok(job.get("permissions")):
            problems.add("permissions-job")
        runner_text = list(_strings(job.get("runs-on")))
        runner_text += list(_strings((job.get("strategy") or {}).get("matrix")))
        if any("self-hosted" in s.lower() for s in runner_text):
            problems.add("self-hosted")
        for step in job.get("steps") or []:
            uses = step.get("uses")
            if uses and not uses.startswith("./") and not PINNED.search(uses):
                problems.add("unpinned")
    return sorted(problems)


def test_shipped_workflows_exist():
    assert list(WORKFLOWS.glob("*.yml")), "no workflow files found"


@pytest.mark.parametrize(
    "path", sorted(p for p in WORKFLOWS.iterdir() if p.is_file()), ids=lambda p: p.name
)
def test_shipped_workflow_is_quiet(path):
    assert check_workflow(path) == []


def test_shipped_ci_matrix_and_steps():
    text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    for needle in ("runs-on: ubuntu-latest", '"3.10"', '"3.12"', "make test"):
        assert needle in text
    assert "macos" not in text  # README says where the tests run on a Mac


def test_quiet_fixture_is_quiet():
    assert check_workflow(FIXTURES / "quiet_ok.yml") == []


@pytest.mark.parametrize(
    "name, code",
    [
        ("fire_trigger.yml", "trigger"),
        ("fire_permissions_top.yml", "permissions-top"),
        ("fire_permissions_job.yml", "permissions-job"),
        ("fire_unpinned.yml", "unpinned"),
        ("fire_secrets.yml", "secrets"),
        ("fire_self_hosted.yml", "self-hosted"),
    ],
)
def test_fire_fixture_fires_only_its_check(name, code):
    assert check_workflow(FIXTURES / name) == [code]
