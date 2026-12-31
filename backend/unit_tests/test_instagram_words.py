import pytest

from app.services.instagram_words import matches


@pytest.mark.parametrize("text,word", [
    ("book pls", "BOOK"), ("  BooK!!! ", "book"), ("😊book😊", "BOOK"), ("#book", "BOOK"),
    ("I want to book  now.", "Book now"), ("𝐁𝐎𝐎𝐊", "book"), ("price?", "PRICE"),
    ("ബുക്ക് ചെയ്യണം", "ബുക്ക്"), ("വിലയെത്ര? ബുക്ക്!", "ബുക്ക്"),
    ("ഞാന്‍ വരാം", "ഞാൻ"), ("புக் செய்ய வேண்டும்", "புக்"), ("ಬುಕ್ ಮಾಡಿ", "ಬುಕ್"),
    ("బుక్ చేయండి", "బుక్"), ("मुझे बुक करना है", "बुक"),
])
def test_whole_word_matches(text, word):
    assert matches(text, [word])


@pytest.mark.parametrize("text,word", [
    ("facebook", "BOOK"), ("books", "BOOK"), ("@book_salon hi", "book"), ("", "BOOK"),
    ("😊", "BOOK"), ("now book", "book now"), ("ഫേസ്ബുക്ക്", "ബുക്ക്"),
    ("ஃபேஸ்புக்", "புக்"), ("ಫೇಸ್‌ಬುಕ್", "ಬುಕ್"), ("ఫేస్‌బుక్", "బుక్"), ("फेसबुक", "बुक"),
    ("बुकिंग", "बुक"),
])
def test_part_of_a_word_does_not_match(text, word):
    assert not matches(text, [word])
