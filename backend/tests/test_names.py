"""Tests for auto-generated two-word timer/alarm names."""

import random
import re

from timers_and_alarms.names import WORDS_DIR, generate_name, modifier_words, noun_words

NAME_RE = re.compile(r"^[A-Z][a-z]+ [A-Z][a-z]+$")


def test_shipped_word_lists_load():
    modifiers = modifier_words()
    nouns = noun_words()
    assert len(modifiers) > 100
    assert len(nouns) > 300
    # Every shipped file contributes (spot-check one word per file).
    assert "amber" in modifiers  # colors.txt
    assert "curious" in modifiers  # traits.txt / moods.txt
    assert "fox" in nouns  # animals.txt
    assert "pizza" in nouns  # food.txt
    assert "keyboard" in nouns  # objects.txt
    assert "zeus" in nouns  # mythology.txt
    assert WORDS_DIR.is_dir()


def test_generate_name_two_capitalized_words():
    for seed in range(20):
        name = generate_name(rng=random.Random(seed))
        assert NAME_RE.match(name), name
        first, second = name.lower().split(" ")
        assert first in modifier_words()
        assert second in noun_words()
        assert first != second


def test_generate_name_avoids_existing_names():
    taken = set()
    rng = random.Random(7)
    for _ in range(30):
        name = generate_name(taken, rng=rng)
        assert name.lower() not in taken
        taken.add(name)
    # Case-insensitive: a differently-cased existing name is still avoided
    # whenever the draw differs; deterministic seed keeps this stable.
    existing = [generate_name(rng=random.Random(11))]
    name = generate_name([existing[0].upper()], rng=random.Random(11))
    assert name.lower() != existing[0].lower()


def test_generate_name_missing_words_dir_falls_back(tmp_path):
    name = generate_name(words_dir=tmp_path, rng=random.Random(3))
    assert NAME_RE.match(name), name
