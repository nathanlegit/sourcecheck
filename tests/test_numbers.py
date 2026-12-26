import pytest

from citation_groundedness import (
    check_numbers_grounded,
    extract_numbers,
    load_chunk_texts,
)

@pytest.fixture(scope="module")
def chunk_texts():
    return load_chunk_texts("corpus/parsed/nist.jsonl", "corpus/parsed/eu_ai_act.jsonl")

def test_space_grouped_number_is_a_number():
    assert extract_numbers("fines of up to EUR 35 000 000") == ["35000000"]

def test_comma_grouped_number_matches_space_grouped():
    assert extract_numbers("EUR 35,000,000") == ["35000000"]

def test_percent_with_space_equals_no_space():
    assert extract_numbers("7 %") == ["7%"]
    assert extract_numbers("7%") == ["7%"]

def test_decimals_are_not_touched():
    assert extract_numbers("version 2.5") == ["2.5"]

def test_one_only_counts_before_a_time_unit():
    assert extract_numbers("within one year") == ["1"]
    assert extract_numbers("one of the following") == []

def test_faithful_claim_passes_on_real_article_99_3(chunk_texts):
    claim = "Fines can reach EUR 35,000,000 or 7% of turnover [Article 99(3)]."
    grounded, missing = check_numbers_grounded(claim, chunk_texts["eu:article-99-3"])
    assert grounded, f"faithful claim wrongly failed, missing {missing}"

def test_fabricated_amount_fails_on_real_article_99_3(chunk_texts):
    claim = "Fines can reach EUR 35,000 [Article 99(3)]."
    grounded, _ = check_numbers_grounded(claim, chunk_texts["eu:article-99-3"])
    assert not grounded

def test_fabricated_percent_fails_on_real_article_99_3(chunk_texts):
    claim = "Fines can reach 9% of turnover [Article 99(3)]."
    grounded, _ = check_numbers_grounded(claim, chunk_texts["eu:article-99-3"])
    assert not grounded

def test_magnitude_word_becomes_full_number():
    assert extract_numbers("fines of up to EUR 35 million") == ["35000000"]
    assert extract_numbers("EUR 1.5 million") == ["1500000"]


def test_million_claim_matches_grouped_digits_in_chunk(chunk_texts):
    claim = "Fines can reach EUR 35 million or 7% of turnover [Article 99(3)]."
    grounded, missing = check_numbers_grounded(claim, chunk_texts["eu:article-99-3"])
    assert grounded, f"faithful claim wrongly failed, missing {missing}"


def test_fabricated_million_amount_fails(chunk_texts):
    claim = "Fines can reach EUR 40 million [Article 99(3)]."
    grounded, _ = check_numbers_grounded(claim, chunk_texts["eu:article-99-3"])
    assert not grounded

def test_document_names_are_not_claimed_numbers():
    chunk = "Legal and regulatory requirements involving AI are understood."
    claim = "According to the NIST AI RMF 1.0, requirements are understood [Govern 1.1]."
    grounded, missing = check_numbers_grounded(claim, chunk)
    assert grounded, f"document name wrongly treated as a claim, missing {missing}"

def test_a_sentence_may_name_the_article_it_cites(chunk_texts):
    claim = "Article 99(3) sets fines for the prohibited practices [Article 99(3)]."
    grounded, missing = check_numbers_grounded(
        claim, chunk_texts["eu:article-99-3"], "eu:article-99-3"
    )
    assert grounded, f"the cited article's own number wrongly flagged, missing {missing}"

def test_a_made_up_cross_reference_is_still_caught(chunk_texts):
    claim = "Fines are also covered by Article 87 [Article 99(3)]."
    grounded, _ = check_numbers_grounded(
        claim, chunk_texts["eu:article-99-3"], "eu:article-99-3"
    )
    assert not grounded