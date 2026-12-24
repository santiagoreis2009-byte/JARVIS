from app.knowledge.context import topic_words


def test_generic_request_words_are_ignored():
    words = topic_words(
        "escreve um programa em python que mostre os primeiros 10 números primos"
    ).split()

    assert "python" in words and "primos" in words
    assert not {"escreve", "programa", "mostre", "primeiros"} & set(words)
