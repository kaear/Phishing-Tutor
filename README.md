# AI Phishing Awareness Tutor

A web game that teaches people to spot phishing emails. Players read 10 emails, decide which are fake, and explain why. They get feedback on their **reasoning**, not just their answer, and a quiz before and after measures what they learned.

![An email in the game with feedback on the player's explanation](docs/screenshot.png)

## How it works

```
Browser (HTML, CSS, JavaScript)
   |  JSON
FastAPI server (Python) ---- Gemini API: which clues did the player notice?
   |                         (falls back to word matching if unavailable)
PostgreSQL: sessions, quiz answers, email answers
```

- The server decides whether a verdict is right. The AI only judges the explanation and writes feedback.
- The AI's reply is checked: invented clue numbers are dropped, and unusable replies fall back to word matching.
- The answer key never reaches the browser until the player has answered.
- The quizzes swap order between players, so a harder quiz doesn't skew results.
- No names or emails are stored. All companies and links are fictional.

## Run it

**With Docker** (uses PostgreSQL):

```
docker compose up --build
```

**Without Docker** (uses a local SQLite file):

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000. API docs are at http://localhost:8000/docs.

**Turn on AI feedback:** copy `.env.example` to `.env`, add a Gemini API key from https://aistudio.google.com, and restart. On Gemini's free tier, Google may use what players type to improve its products. Without a key, the game still works using word matching.

## Test it

```
python -m pytest
```

## Check the AI's accuracy

`eval/samples.csv` has 30 sample explanations. For each one:

1. Find that `email_id` in `app/content.json` and look at its `clues`. The first clue is number 0.
2. In `human_clues`, write the numbers of the clues the explanation describes, such as `0;2`. Write `none` if it describes none.

Label them all before running the graders, so their answers don't influence yours. Then run:

```
python -m scripts.evaluate        # word matching only, free
python -m scripts.evaluate --ai   # compare with the AI, takes a few minutes
```

- **Exact match:** how often the grader found exactly the clues you did
- **Precision:** of the clues it marked as noticed, how many you agreed with
- **Recall:** of the clues you marked, how many it found

### Results
On 30 labeled samples, Gemini 3.5 Flash-Lite matched my labels on 30 of 30,
compared with 21 of 30 for word matching.

This is a small set of mostly AI-written samples, and I reviewed five of my
labels with an AI assistant before running the test. Next step: test on
explanations written by real players.

## See player results

```
python -m scripts.report                            # without Docker
docker compose exec web python -m scripts.report    # with Docker
```

## Limits

- The email set is small, and the two quizzes haven't been tested for equal difficulty.
- A higher second score shows short-term improvement only, not lasting behavior change.
