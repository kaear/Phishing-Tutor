from app.content import CONTENT, EMAILS, FORMS, SKILLS, public_email, public_quiz


def test_mix_of_phishing_and_real_emails():
    assert len(EMAILS) == 10
    assert sum(e["is_phishing"] for e in EMAILS.values()) == 6


def test_every_domain_is_reserved():
    """.example domains go nowhere, so nobody can land on a real site."""
    for email in EMAILS.values():
        assert email["from_address"].endswith(".example")
        for link in email["links"]:
            assert link["url"].split("/")[2].endswith(".example")


def test_clues_and_quizzes_are_valid():
    for email in EMAILS.values():
        assert email["clues"] and all(c["skill"] in SKILLS for c in email["clues"])
    assert [q["skill"] for q in FORMS["A"]] == [q["skill"] for q in FORMS["B"]]
    for q in FORMS["A"] + FORMS["B"]:
        assert 0 <= q["answer"] < len(q["options"])


def test_answers_are_hidden():
    for email in CONTENT["emails"]:
        assert not {"is_phishing", "clues"} & public_email(email).keys()
    assert all(q.keys() == {"question", "options"} for q in public_quiz("A"))
