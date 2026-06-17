from app.utils.twitter import clean_handle, extract_post_id


def test_clean_handle() -> None:
    assert clean_handle("@elonmusk") == "elonmusk"
    assert clean_handle("https://x.com/realDonaldTrump") == "realDonaldTrump"


def test_extract_post_id() -> None:
    assert extract_post_id("https://x.com/elonmusk/status/12345") == "12345"
    assert extract_post_id("67890") == "67890"
