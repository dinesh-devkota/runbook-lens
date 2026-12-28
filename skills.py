"""Load Runbook Lens prompt skills from trusted, local Markdown files."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "skills"
_OPENINGS = {
    "triage": 'The closest runbook for initial triage is "{title}".',
    "handoff": 'The next shift can use "{title}" as a possible reference.',
    "briefing": 'The reported issue may relate to the topic covered in "{title}".',
}


def _read_skill(skill_id):
    path = ROOT / skill_id / "SKILL.md"
    text = path.read_text(encoding="utf-8-sig")
    # The bundled files use only three single-line metadata fields.
    header, separator, body = text.partition("\n---\n")
    if not header.startswith("---\n") or not separator or not body.strip():
        raise ValueError(f"{path}: expected metadata and instructions")
    fields = {}
    for row in header.splitlines()[1:]:
        key, colon, value = row.partition(":")
        if key not in ("name", "title", "description") or key in fields or not colon or not value.strip():
            raise ValueError(f"{path}: invalid metadata field {key!r}")
        fields[key] = value.strip()
    if len(fields) != 3 or fields.pop("name") != skill_id:
        raise ValueError(f"{path}: missing metadata or mismatched name")
    return {"id": skill_id, **fields, "instructions": body.strip()}


def load_skills():
    """Read the three packaged skills in display order, independent of the working directory."""
    return {skill_id: _read_skill(skill_id) for skill_id in _OPENINGS}


def offline_intro(skill_id, title):
    """Refer to a retrieved runbook without treating its title as a diagnosis."""
    if skill_id not in _OPENINGS:
        raise ValueError("Unknown skill")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("A runbook title is required")
    return _OPENINGS[skill_id].format(title=" ".join(title.split()))
