from wowbot.items import whole_words


def test_whole_words_skip_names_inside_longer_words():
    rows = [("Helm der Macht", "Helm of Might"), ("Championhelm der Macht", "Champion's Helmet of the Sorcerer")]
    assert whole_words("Was kann der Championhelm der Macht?", rows) == [rows[1]]
    assert whole_words("Helm der Macht", rows) == [rows[0]]
    # Apostrophe zählen nicht, wie bei name_key.
    assert whole_words("Rakshiris Fang", [("Rak'shiris Fang", "Rak'shiri's Fang")]) == [("Rak'shiris Fang", "Rak'shiri's Fang")]
