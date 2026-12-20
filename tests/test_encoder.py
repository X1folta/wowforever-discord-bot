import json
from pathlib import Path

import numpy as np
import pytest
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import Whitespace

from wowbot import encoder
from wowbot.encoder import DIM, Encoder

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "bge_m3.json").read_text(encoding="utf-8"))


class FakeSession:
    """Gibt pro Token einen Vektor aus seiner ID zurück, das erste Token steht für CLS."""

    def __init__(self, inputs=("input_ids", "attention_mask")):
        self.inputs = inputs
        self.feeds = []

    def get_providers(self):
        return ["CPUExecutionProvider"]

    def get_inputs(self):
        return [type("Input", (), {"name": name})() for name in self.inputs]

    def run(self, outputs, feed):
        assert outputs == ["token_embeddings"]
        self.feeds.append(feed)
        ids = feed["input_ids"].astype(np.float32)
        tokens = np.zeros((*ids.shape, DIM), dtype=np.float32)
        tokens[:, :, 0] = ids
        tokens[:, :, 1] = 3.0
        return [tokens]


def word_tokenizer() -> Tokenizer:
    vocab = {"<pad>": 0, "[UNK]": 1, "a": 2, "b": 3, "c": 4}
    tokenizer = Tokenizer(WordLevel(vocab, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = Whitespace()
    return tokenizer


def test_encoder_takes_cls_normalizes_and_keeps_the_input_order():
    session = FakeSession()
    vectors = Encoder(word_tokenizer(), session).encode(["c a a", "b", "a b"])
    assert vectors.shape == (3, DIM) and vectors.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1.0, rtol=1e-6)
    # Erstes Token je Text: c=4, b=3, a=2, der zweite Wert ist immer 3.
    np.testing.assert_allclose(vectors[:, 0] / vectors[:, 1], [4 / 3, 1.0, 2 / 3], rtol=1e-6)


def test_encoder_pads_right_sorts_by_tokens_and_feeds_only_known_inputs():
    session = FakeSession(inputs=("input_ids",))
    texts = ["a " * (i % 7 + 1) for i in range(70)]
    vectors = Encoder(word_tokenizer(), session).encode(texts)
    assert vectors.shape == (70, DIM)
    assert [len(feed["input_ids"]) for feed in session.feeds] == [32, 32, 6]
    assert all(set(feed) == {"input_ids"} and feed["input_ids"].dtype == np.int64 for feed in session.feeds)
    widths = [feed["input_ids"].shape[1] for feed in session.feeds]
    assert widths == sorted(widths)
    first = session.feeds[0]["input_ids"]
    # Kürzester Text "a" vorne, aufgefüllt mit <pad> auf die Breite des längsten im Batch.
    assert widths[0] == 4 and first[0].tolist() == [2, 0, 0, 0] and first[-1].tolist() == [2, 2, 2, 2]


def test_padding_is_masked_and_does_not_change_the_cls_vector():
    session = FakeSession()
    alone = Encoder(word_tokenizer(), session).encode(["b"])
    together = Encoder(word_tokenizer(), session).encode(["b", "c a a a"])
    feed = session.feeds[-1]
    assert feed["input_ids"].tolist() == [[3, 0, 0, 0], [4, 2, 2, 2]]
    assert feed["attention_mask"].tolist() == [[1, 0, 0, 0], [1, 1, 1, 1]]
    np.testing.assert_allclose(together[0], alone[0])


def test_batches_stay_within_the_token_budget():
    lengths = [encoder.MAX_TOKENS] * 3 + [10] * 40 + [700] * 30
    groups = encoder.batches(lengths)
    assert sorted(i for group in groups for i in group) == list(range(len(lengths)))
    assert all(len(group) <= encoder.BATCH for group in groups)
    assert all(len(group) * max(lengths[i] for i in group) <= encoder.BATCH_TOKENS for group in groups)
    # 8 kurze Texte teilen sich den Batch mit 15 langen, 23 x 700 bleibt unter dem Budget.
    assert [len(group) for group in groups] == [32, 23, 15, 2, 1]


def test_encoder_returns_an_empty_matrix_for_no_texts():
    assert Encoder(word_tokenizer(), FakeSession()).encode([]).shape == (0, DIM)


def test_directml_is_preferred_and_cpu_stays_as_fallback(monkeypatch):
    monkeypatch.setattr(encoder.onnxruntime, "get_available_providers",
                        lambda: ["DmlExecutionProvider", "CPUExecutionProvider"])
    assert encoder.providers(1) == [("DmlExecutionProvider", {"device_id": 1}), "CPUExecutionProvider"]
    monkeypatch.setattr(encoder.onnxruntime, "get_available_providers", lambda: ["CPUExecutionProvider"])
    assert encoder.providers(0) == ["CPUExecutionProvider"]


def test_fixture_matches_the_pinned_model():
    assert len(FIXTURE["texts"]) == len(FIXTURE["input_ids"]) == len(FIXTURE["vectors"])
    assert all(len(vector) == DIM for vector in FIXTURE["vectors"])


@pytest.mark.model
def test_tokenizer_matches_the_reference_ids():
    tokenizer = encoder.load_tokenizer(encoder.model_dir(local_only=True))
    for text, expected in zip(FIXTURE["texts"], FIXTURE["input_ids"]):
        ids = tokenizer.encode(text).ids
        if isinstance(expected, dict):
            assert len(ids) == expected["length"] == encoder.MAX_TOKENS
            assert ids[:8] == expected["head"] and ids[-8:] == expected["tail"]
        else:
            assert ids == expected


@pytest.fixture(params=["default", "cpu"])
def model_encoder(request, monkeypatch):
    # default ist lokal DirectML, cpu der Weg auf dem Server. Der lange Text kostet dort 40 s, er prüft nur
    # die Kürzung und die ist im Tokenizer für beide Wege gleich.
    if request.param == "cpu":
        monkeypatch.setattr(encoder.onnxruntime, "get_available_providers", lambda: ["CPUExecutionProvider"])
        model = Encoder.from_folder(encoder.model_dir(local_only=True))
        assert model.provider == "CPUExecutionProvider"
        return model, 3
    return encoder.load(local_only=True), len(FIXTURE["texts"])


@pytest.mark.model
def test_encoder_matches_the_torch_reference_vectors(model_encoder):
    model, count = model_encoder
    vectors = model.encode(FIXTURE["texts"][:count])
    reference = np.array(FIXTURE["vectors"][:count], dtype=np.float32)
    assert vectors.shape == (count, DIM)
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5)
    cosine = np.sum(vectors * reference, axis=1) / np.linalg.norm(reference, axis=1)
    assert cosine.min() > 0.99999


def test_revision_warning_only_when_the_index_comes_from_another_or_unknown_model():
    assert encoder.revision_warning(encoder.REVISION) is None
    other = encoder.revision_warning("0123456789" * 4)
    assert "bge-m3 0123456" in other and encoder.REVISION[:7] in other
    assert "keine Modellrevision" in encoder.revision_warning(None)


def test_verify_accepts_matching_files_and_names_a_changed_one(tmp_path, monkeypatch):
    import hashlib

    (tmp_path / "onnx").mkdir()
    (tmp_path / "onnx" / "model.onnx").write_bytes(b"graph")
    (tmp_path / "tokenizer.json").write_bytes(b"{}")
    files = {name: hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
             for name in ("onnx/model.onnx", "tokenizer.json")}
    monkeypatch.setattr(encoder, "FILES", files)
    encoder.verify(tmp_path)
    (tmp_path / "tokenizer.json").write_bytes(b"{ }")
    with pytest.raises(SystemExit, match="tokenizer.json"):
        encoder.verify(tmp_path)


def test_check_looks_only_into_the_cache_and_fetch_verifies(monkeypatch, tmp_path, capsys):
    calls = []
    monkeypatch.setattr(encoder, "model_dir", lambda local_only=False: calls.append(local_only) or tmp_path)
    monkeypatch.setattr(encoder, "verify", lambda folder: calls.append("verify"))
    monkeypatch.setattr("sys.argv", ["encoder", "--check"])
    encoder.main()
    monkeypatch.setattr("sys.argv", ["encoder"])
    encoder.main()
    assert calls == [True, False, "verify"]
    assert encoder.REVISION[:7] in capsys.readouterr().out


def test_missing_model_ends_with_a_clear_message(monkeypatch):
    def missing(local_only=False):
        raise FileNotFoundError("kein Snapshot")

    monkeypatch.setattr(encoder, "model_dir", missing)
    monkeypatch.setattr("sys.argv", ["encoder", "--check"])
    with pytest.raises(SystemExit, match="fehlt im Cache"):
        encoder.main()
