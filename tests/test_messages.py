from wowbot.bot.messages import split_message


def test_short_text_stays_whole():
    assert split_message("Hallo") == ["Hallo"]


def test_long_text_respects_limit_and_keeps_words():
    text = " ".join(["wort"] * 1000)
    parts = split_message(text)
    assert all(len(part) <= 2000 for part in parts)
    assert " ".join(parts) == text


def test_prefers_paragraph_breaks():
    parts = split_message("a" * 1500 + "\n\n" + "b" * 1500)
    assert parts == ["a" * 1500, "b" * 1500]


def test_text_without_spaces_is_cut_hard():
    parts = split_message("x" * 4500)
    assert [len(part) for part in parts] == [2000, 2000, 500]
