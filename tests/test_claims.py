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