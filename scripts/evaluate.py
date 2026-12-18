"""Checks how often each grader agrees with your own labels.

First fill in the human_clues column of eval/samples.csv. Then run:
  python -m scripts.evaluate          word matching only (free)
  python -m scripts.evaluate --ai     also the AI (one call per sample)
"""
import argparse
import csv
import sys
from pathlib import Path

from app import tutor
from app.content import EMAILS

SAMPLES = Path(__file__).parent.parent / "eval" / "samples.csv"


def parse_label(text: str, clue_count: int) -> set[int]:
    """'0;2' means clues 0 and 2 were noticed. 'none' means no clues were."""
    text = text.strip().lower()
    if text == "none":
        return set()
    clues = {int(part) for part in text.split(";")}  # blank or non-number raises ValueError
    if not all(0 <= c < clue_count for c in clues):
        raise ValueError("no such clue")
    return clues


def score(predictions: list[set[int]], labels: list[set[int]]) -> dict[str, float]:
    hits = sum(len(p & l) for p, l in zip(predictions, labels))
    predicted, actual = sum(map(len, predictions)), sum(map(len, labels))
    return {
        "exact": sum(p == l for p, l in zip(predictions, labels)) / len(labels),
        "precision": hits / predicted if predicted else 0.0,
        "recall": hits / actual if actual else 0.0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ai", action="store_true")
    use_ai = parser.parse_args().ai

    with SAMPLES.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    labels = []
    for row in rows:
        try:
            labels.append(parse_label(row["human_clues"], len(EMAILS[int(row["email_id"])]["clues"])))
        except ValueError:
            sys.exit(f"Sample {row['sample_id']} needs a label in human_clues, like 0;2 or none. See the README.")
    if use_ai and not tutor.ai_available():
        sys.exit("Add ANTHROPIC_API_KEY to your .env file first.")

    graders = {"Word matching": tutor.keyword_grade}
    if use_ai:
        graders["AI"] = tutor.ai_grade
    print(f"{len(rows)} samples\n{'Grader':<16}{'Exact match':>12}{'Precision':>12}{'Recall':>10}")
    for name, grader in graders.items():
        predictions = [set(grader(EMAILS[int(r["email_id"])], r["verdict"] == "phishing", r["explanation"]).clues_found)
                       for r in rows]
        s = score(predictions, labels)
        print(f"{name:<16}{s['exact']:>12.0%}{s['precision']:>12.0%}{s['recall']:>10.0%}")


if __name__ == "__main__":
    main()
