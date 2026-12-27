"""Rules every plugin file must keep (spec 7.1, plan Global constraints)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_FACING = ["skills", "agents", "commands", "rules"]
ALL_PLUGIN = MODEL_FACING + ["hooks", "scripts", ".claude-plugin"]


def files(folders):
    for name in folders:
        base = ROOT / name
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                yield p


def text(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def test_no_upstream_skill_refs():
    bad = [str(p) for p in files(MODEL_FACING) if "superpowers:" in text(p)]
    assert bad == []


IDENTITY = re.compile(r"git commit|git push|git tag|gh issue comment|Co-Authored-By", re.I)


def test_no_identity_instructions():
    bad = []
    for p in files(MODEL_FACING):
        for n, line in enumerate(text(p).splitlines(), 1):
            if IDENTITY.search(line) and "never" not in line.lower():
                bad.append(f"{p}:{n}: {line.strip()}")
    assert bad == []


def test_approval_rule_present():
    for name in ("using-sidekick", "running-plans"):
        assert "that request is the approval" in text(ROOT / "skills" / name / "SKILL.md"), name


def test_pr_posts_can_be_approved():
    for name in ("using-sidekick", "running-plans", "receiving-code-review"):
        assert "comment, a review, or a thread reply on a pull request" in \
            text(ROOT / "skills" / name / "SKILL.md"), name


REPO_NAMES = re.compile(r"\b(BVC|bvc|Stratum|AMML|amml|Minecraft|levi-\w+)\b")


def test_no_repo_specific_names():
    bad = []
    for p in files(ALL_PLUGIN):
        if p.suffix in {".png", ".jpg"}:
            continue
        for n, line in enumerate(text(p).splitlines(), 1):
            if REPO_NAMES.search(line):
                bad.append(f"{p}:{n}: {line.strip()}")
    assert bad == []
