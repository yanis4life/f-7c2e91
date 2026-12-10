import pytest

from app.quran.generator import validate_entry


def entry():
    return {"id": "002255", "surah": 2, "ayah": 255, "text": "أ ب",
            "words": [{"text": "أ", "start": 0, "end": 1}, {"text": "ب", "start": 1, "end": 2}],
            "audio_sha256": "a"*64, "background_sha256": "b"*64,
            "background_url": "https://example.org/landscape.jpg"}


def test_exact_words_and_timing_required():
    assert validate_entry(entry())
    data = entry()
    data["words"][1]["start"] = 0.5
    with pytest.raises(ValueError):
        validate_entry(data)
    data = entry()
    data["text"] = "different"
    with pytest.raises(ValueError):
        validate_entry(data)
    data = entry()
    data["audio_sha256"] = ""
    with pytest.raises(ValueError):
        validate_entry(data)


def test_nan_alignment_is_rejected():
    data = entry()
    data["words"][0]["end"] = float("nan")
    with pytest.raises(ValueError):
        validate_entry(data)
