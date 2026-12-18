"""Loads the emails and quizzes, and hides the answers from the browser."""
import json
from pathlib import Path

CONTENT = json.loads((Path(__file__).parent / "content.json").read_text(encoding="utf-8"))
EMAILS = {email["id"]: email for email in CONTENT["emails"]}
SKILLS = CONTENT["skills"]
FORMS = {"A": CONTENT["quiz"]["form_a"], "B": CONTENT["quiz"]["form_b"]}


def public_email(email: dict) -> dict:
    """An email without its answer key."""
    return {k: v for k, v in email.items() if k not in ("is_phishing", "clues")}


def public_quiz(form: str) -> list[dict]:
    """A quiz without its answers."""
    return [{"question": q["question"], "options": q["options"]} for q in FORMS[form]]
