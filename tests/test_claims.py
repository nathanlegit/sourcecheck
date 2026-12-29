from citation_groundedness import score_answer

def test_bare_article_citation_is_scored_and_not_dropped():
    chunk_texts = {"eu:article-113-1": "These rules apply from 2 August 2026."}
    answer_text = "The rules apply from 2 August 2026 [Article 113]."

    results = score_answer(answer_text, chunk_texts)

    assert len(results) == 1
    assert results[0]["chunk_id"] == "eu:article-113-1"

def test_care_article_claim_is_checked():
    chunk_texts = {"eu:article-113-1": "These rules apply from 2 August 2026."}
    answer_text = "The rules apply from 3 August 2026 [Article 113]."

    results = score_answer(answer_text, chunk_texts)

    assert results[0]["numbers_grounded"] is False

def test_list_markers_are_not_read_as_numbers():
    chunk_texts = {
        "nist:govern-1.1": "Legal and regulatory requirements involving AI are understood, managed, and documented."
    }
    answer_text = (
        "Two points:\n"
        "1. Requirements are understood [Govern 1.1]\n"
        "2. Requirements are documented [Govern 1.1]\n"
    )

    results = score_answer(answer_text, chunk_texts)

    assert len(results) == 2
    assert all(r["numbers_grounded"] for r in results)


def test_bullets_without_full_stops_are_separate_claims():
    chunk_texts = {
        "nist:govern-1.1": "The limit is 35 units.",
        "nist:manage-3.1": "The limit is 7 units.",
    }
    answer_text = (
        "- The first limit is 35 units [Govern 1.1]\n"
        "- The second limit is 7 units [Manage 3.1]\n"
    )

    results = score_answer(answer_text, chunk_texts)

    assert len(results) == 2
    assert all(r["numbers_grounded"] for r in results)


def test_citation_after_full_stop_keeps_its_sentence():
    chunk_texts = {
        "nist:govern-1.4": "The risk management process and its outcomes are established through transparent policies."
    }
    answer_text = "The process is established through transparent policies. [Govern 1.4]"

    results = score_answer(answer_text, chunk_texts)

    assert len(results) == 1
    assert "transparent policies" in results[0]["sentence"]


def test_number_before_trailing_citation_is_checked():
    chunk_texts = {
        "eu:article-99-3": "fines of up to 7 % of its total worldwide annual turnover"
    }
    answer_text = "Fines can reach 9% of worldwide turnover. [Article 99(3)]"

    results = score_answer(answer_text, chunk_texts)

    assert results[0]["numbers_grounded"] is False