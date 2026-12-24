"""Auto-generated names for timers and alarms created without one.

Word lists ship in ``words/`` (one word per line), copied from the
sibling project's ``assets/words/`` (syncore). Like syncore, names are
``<modifier> <noun>``: the first word comes from the modifier lists
(colors, traits, moods), the second from the noun lists (food, objects,
animals, mythology), each capitalized, separated by a single space.
"""

from __future__ import annotations

import secrets
from functools import cache
from pathlib import Path

WORDS_DIR = Path(__file__).parent / "words"

MODIFIER_FILES = ("colors.txt", "traits.txt", "moods.txt")
NOUN_FILES = ("food.txt", "objects.txt", "animals.txt", "mythology.txt")

# Used only if the shipped word files are missing (broken install); the
# "every timer/alarm has a name" invariant must hold regardless.
_FALLBACK_MODIFIERS = ("amber", "calm", "golden", "quiet", "swift")
_FALLBACK_NOUNS = ("fox", "otter", "pineapple", "clock", "dragon")


def _load_file(path: Path) -> tuple[str, ...]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ()
    words = []
    seen = set()
    for line in lines:
        word = line.strip().lower()
        if word and not word.startswith("#") and word not in seen:
            seen.add(word)
            words.append(word)
    return tuple(words)


@cache
def _load_group(files: tuple[str, ...], words_dir: str) -> tuple[str, ...]:
    words = []
    seen = set()
    for name in files:
        for word in _load_file(Path(words_dir) / name):
            if word not in seen:
                seen.add(word)
                words.append(word)
    return tuple(words)


def modifier_words(words_dir: Path | None = None) -> tuple[str, ...]:
    return _load_group(MODIFIER_FILES, str(words_dir or WORDS_DIR)) or _FALLBACK_MODIFIERS


def noun_words(words_dir: Path | None = None) -> tuple[str, ...]:
    return _load_group(NOUN_FILES, str(words_dir or WORDS_DIR)) or _FALLBACK_NOUNS


def generate_name(existing=(), *, words_dir: Path | None = None, rng=None) -> str:
    """Random two-word name ("Amber Fox"), avoiding names in `existing`.

    Modifiers and nouns are drawn independently (like syncore's SSH key
    names); the same word twice in different capitalisation is retried.
    After 50 clashes the last candidate is returned anyway, so naming
    never blocks creation.
    """
    choose = (rng or secrets.SystemRandom()).choice
    modifiers = modifier_words(words_dir)
    nouns = noun_words(words_dir)
    taken = {str(name).strip().lower() for name in existing if str(name).strip()}
    candidate = ""
    for _ in range(50):
        modifier = choose(modifiers)
        noun = choose(nouns)
        if modifier.lower() == noun.lower():
            continue
        candidate = f"{modifier.capitalize()} {noun.capitalize()}"
        if candidate.lower() not in taken:
            return candidate
    return candidate or f"{modifiers[0].capitalize()} {nouns[0].capitalize()}"


__all__ = ["WORDS_DIR", "MODIFIER_FILES", "NOUN_FILES", "modifier_words", "noun_words", "generate_name"]
