"""Does a comment hold one of the owner's words? The whole word, in any script."""

import re
import unicodedata

MENTION = re.compile(r"@[\w.]+")
# Older phones write these Malayalam letters with a joiner. Newer phones use one letter.
CHILLU = {
    "\u0d23\u0d4d\u200d": "\u0d7a", "\u0d28\u0d4d\u200d": "\u0d7b",
    "\u0d30\u0d4d\u200d": "\u0d7c", "\u0d32\u0d4d\u200d": "\u0d7d",
    "\u0d33\u0d4d\u200d": "\u0d7e", "\u0d15\u0d4d\u200d": "\u0d7f",
}


def tokens(text):
    """Letters, numbers and the signs that belong to them. Everything else separates words."""
    text = MENTION.sub(" ", text)
    for old, new in CHILLU.items():
        text = text.replace(old, new)
    text = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).casefold())
    kept = []
    for letter in text:
        if letter in "\u200b\u200c\u200d\u2060\ufeff" or "\ufe00" <= letter <= "\ufe0f":
            continue  # Invisible joiners and emoji styles.
        kept.append(letter if unicodedata.category(letter)[0] in "LNM" else " ")
    return "".join(kept).split()


def matches(text, words):
    found = tokens(text)
    for word in words:
        wanted = tokens(word)
        size = len(wanted)
        if wanted and any(found[at:at + size] == wanted for at in range(len(found) - size + 1)):
            return True
    return False
