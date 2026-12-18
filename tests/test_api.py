from app import tutor
from app.content import EMAILS, FORMS


def start(client):
    return f"/api/sessions/{client.post('/api/sessions').json()['session_id']}"


def take_quiz(client, url, phase, form, right=True):
    answers = [q["answer"] if right else (q["answer"] + 1) % 3 for q in FORMS[form]]
    return client.post(f"{url}/quiz/{phase}", json={"answers": answers})


def answer_email(client, url, email_id, said=True, why="the sender address"):
    return client.post(f"{url}/emails/{email_id}", json={"said_phishing": said, "explanation": why})


def test_full_game(client):
    url = start(client)
    assert len(client.get(f"{url}/quiz/pre").json()) == 5
    assert take_quiz(client, url, "pre", "A", right=False).status_code == 200
    for email in client.get(f"{url}/emails").json():
        assert "is_phishing" not in email
        assert answer_email(client, url, email["id"], EMAILS[email["id"]]["is_phishing"]).json()["is_correct"]
    assert take_quiz(client, url, "post", "B").json() == {"stage": "done"}
    results = client.get(f"{url}/results").json()
    assert (results["pre_score"], results["post_score"], results["email_score"]) == (0, 5, 10)
    assert len(results["review"]) == 5


def test_steps_cannot_be_skipped(client):
    url = start(client)
    assert client.get(f"{url}/emails").status_code == 409
    assert answer_email(client, url, 1).status_code == 409
    assert client.get(f"{url}/quiz/post").status_code == 409
    assert client.get(f"{url}/results").status_code == 409


def test_first_answer_counts(client):
    url = start(client)
    take_quiz(client, url, "pre", "A")
    first = answer_email(client, url, 1, said=False).json()
    assert answer_email(client, url, 1, said=True).json() == first
    assert take_quiz(client, url, "pre", "A").status_code == 409


def test_quiz_order_alternates(client):
    first = [client.get(f"{start(client)}/quiz/pre").json()[0]["question"] for _ in range(4)]
    assert first[0] == first[2] != first[1] == first[3]


def test_bad_input_is_rejected(client):
    url = start(client)
    assert client.post(f"{url}/quiz/pre", json={"answers": [0]}).status_code == 422
    assert client.post(f"{url}/quiz/pre", json={"answers": [9] * 5}).status_code == 422
    take_quiz(client, url, "pre", "A")
    assert answer_email(client, url, 1, why="x" * 601).status_code == 422
    assert answer_email(client, url, 99).status_code == 404
    assert client.get("/api/sessions/nope").status_code == 404


def test_refresh_keeps_progress(client):
    url = start(client)
    take_quiz(client, url, "pre", "A")
    answer_email(client, url, 3)
    state = client.get(url).json()
    assert state["stage"] == "emails" and list(state["answered"]) == ["3"]


def test_daily_ai_limit(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("MAX_AI_CALLS_PER_DAY", "1")
    monkeypatch.setattr(tutor, "ai_grade", lambda *_: tutor.Grade([0], "Good eye.", "ai"))
    url = start(client)
    take_quiz(client, url, "pre", "A")
    assert answer_email(client, url, 1).json()["source"] == "ai"
    assert answer_email(client, url, 3).json()["source"] == "keyword"


def test_page_and_health(client):
    page = client.get("/")
    assert page.status_code == 200 and "default-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/health").json() == {"ok": True, "ai_feedback": False}
