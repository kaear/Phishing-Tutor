"""Checks how often each grader agrees with your own labels.

First fill in the human_clues column of eval/samples.csv. Then run:
  python -m scripts.evaluate          word matching only (free)
  python -m scripts.evaluate --ai     also the AI (one call per sample)

AI answers are saved in eval/ai_results.json, so if you hit a daily limit you can run
it again later and it picks up where it stopped. Changing the prompt, the model or a
sample makes a new call for it.
"""
import argparse
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

import httpx

from app import tutor
from app.content import EMAILS

EVAL = Path(__file__).parent.parent / "eval"
SAMPLES = EVAL / "samples.csv"
SAVED = EVAL / "ai_results.json"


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


def ask_ai(args: tuple, waits=(20, 40, 60)) -> tutor.Grade:
    """Calls the AI, waiting and trying again if it is busy or we are going too fast."""
    for wait in (*waits, None):
        try:
            return tutor.ai_grade(*args)
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            if status in (429, 500, 503) and wait is not None:
                print(f"  Busy or over the rate limit. Trying again in {wait} seconds...")
                time.sleep(wait)
                continue
            if status == 429:
                sys.exit("Still over the free limit. Your progress is saved, so run this again later.")
            try:
                reason = error.response.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                reason = "no details given"
            sys.exit(f"Google returned error {status}: {reason}")
        except httpx.TransportError:
            sys.exit("Couldn't reach Google. Check your internet. Your progress is saved.")
        except ValueError:  # unusable reply: try again, then count it as finding nothing
            if wait is None:
                return tutor.Grade([], "", "ai")


def ai_predictions(samples: list[tuple], pause: float) -> list[set[int]]:
    saved = json.loads(SAVED.read_text(encoding="utf-8")) if SAVED.exists() else {}
    predictions = []
    for number, args in enumerate(samples, 1):
        content = tutor.MODEL + tutor.SYSTEM_PROMPT + tutor.build_user_message(*args)
        key = hashlib.sha256(content.encode()).hexdigest()[:16]
        if key not in saved:
            print(f"Asking the AI about sample {number} of {len(samples)}")
            result = ask_ai(args)
            saved[key] = {"model": tutor.MODEL, "explanation": args[2],
                          "clues_found": result.clues_found, "feedback": result.feedback}
            SAVED.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
            time.sleep(pause)  # stay under the free requests-per-minute limit
        predictions.append(set(saved[key]["clues_found"]))
    return predictions


def show(clues: set[int]) -> str:
    return ";".join(map(str, sorted(clues))) or "none"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ai", action="store_true", help="also grade with the AI")
    parser.add_argument("--pause", type=float, default=7, help="seconds between AI calls")
    options = parser.parse_args()

    with SAMPLES.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    labels, samples = [], []
    for row in rows:
        email = EMAILS[int(row["email_id"])]
        try:
            labels.append(parse_label(row["human_clues"], len(email["clues"])))
        except ValueError:
            sys.exit(f"Sample {row['sample_id']} needs a label in human_clues, like 0;2 or none. See the README.")
        samples.append((email, row["verdict"] == "phishing", row["explanation"]))
    if options.ai and not tutor.ai_available():
        sys.exit("Add GEMINI_API_KEY to your .env file first.")

    results = {"Word matching": [set(tutor.keyword_grade(*s).clues_found) for s in samples]}
    if options.ai:
        results["AI"] = ai_predictions(samples, options.pause)

    print(f"{len(rows)} samples\n{'Grader':<16}{'Exact match':>12}{'Precision':>12}{'Recall':>10}")
    for name, predictions in results.items():
        s = score(predictions, labels)
        print(f"{name:<16}{s['exact']:>12.0%}{s['precision']:>12.0%}{s['recall']:>10.0%}")

    if options.ai:
        print(f"\nModel: {tutor.MODEL}\nWhere the AI disagreed with you:")
        for row, label, guess in zip(rows, labels, results["AI"]):
            if label != guess:
                print(f"  Sample {row['sample_id']}: you {show(label)}, AI {show(guess)} | {row['explanation']}")


if __name__ == "__main__":
    main()
