"""Prints results across everyone who has played. Run: python -m scripts.report"""
from collections import Counter

from sqlalchemy import select

from app.db import Base, SessionLocal, engine
from app.models import EmailAnswer, PlaySession


def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        finished = db.scalars(select(PlaySession).where(PlaySession.completed_at.is_not(None))).all()
        print(f"Finished games: {len(finished)}")
        if finished:
            for phase, name in (("pre", "First quiz"), ("post", "Second quiz")):
                answers = [a for play in finished for a in play.quiz_answers if a.phase == phase]
                print(f"{name}: {sum(a.is_correct for a in answers) / len(answers):.0%} correct")
        mistakes = Counter(db.scalars(select(EmailAnswer.mistake_type)))
        if mistakes:
            print("\nMistakes across all email answers:")
            for name, count in mistakes.most_common():
                print(f"  {name:<22}{count}")


if __name__ == "__main__":
    main()
