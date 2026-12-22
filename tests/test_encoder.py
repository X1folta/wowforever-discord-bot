import json
import os
import shutil
from pathlib import Path

import numpy as np
import onnxruntime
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
    with pytest.raises(SystemExit, match="fehlt: kein Snapshot"):
        encoder.main()


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte, value = value & 0x7F, value >> 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def _field(number: int, value: int | bytes | str) -> bytes:
    if isinstance(value, int):
        return _varint(number << 3) + _varint(value)
    data = value.encode() if isinstance(value, str) else value
    return _varint(number << 3 | 2) + _varint(len(data)) + data


def tiny_model(folder: Path) -> None:
    """Y = X + W mit W in model.onnx_data, Protobuf von Hand wie bei bge-m3, ohne das Paket onnx."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.onnx_data").write_bytes(np.array([2.0], dtype=np.float32).tobytes())
    entry = lambda key, value: _field(1, key) + _field(2, value)  # noqa: E731
    weight = (_field(1, 1) + _field(2, 1) + _field(8, "W") + _field(13, entry("location", "model.onnx_data"))
              + _field(13, entry("offset", "0")) + _field(13, entry("length", "4")) + _field(14, 1))
    shape = _field(2, _field(1, _field(1, 1)))
    value = lambda name: _field(1, name) + _field(2, _field(1, _field(1, 1) + shape))  # noqa: E731
    node = _field(1, "X") + _field(1, "W") + _field(2, "Y") + _field(4, "Add")
    graph = _field(1, node) + _field(2, "tiny") + _field(5, weight) + _field(11, value("X")) + _field(12, value("Y"))
    (folder / "model.onnx").write_bytes(_field(1, 8) + _field(8, _field(1, "") + _field(2, 13)) + _field(7, graph))


def fake_hub(tmp_path: Path, source: Path):
    """snapshot_download wie im Hub: ohne local_dir Symlinks in blobs/, mit local_dir echte Dateien."""
    calls = []

    def download(repo, revision, allow_patterns, local_dir=None, local_files_only=False):
        calls.append(local_dir)
        if local_dir is not None:
            for name in allow_patterns:
                (Path(local_dir) / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, Path(local_dir) / name)
            return str(local_dir)
        snapshot = tmp_path / "hub" / "snapshots" / revision
        for i, name in enumerate(allow_patterns):
            blob = tmp_path / "hub" / "blobs" / f"blob{i}"
            blob.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, blob)
            (snapshot / name).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(os.path.relpath(blob, (snapshot / name).parent), snapshot / name)
        return str(snapshot)

    return download, calls


@pytest.fixture
def model_source(tmp_path, monkeypatch):
    source = tmp_path / "source"
    tiny_model(source / "onnx")
    (source / "onnx" / "Constant_7_attr__value").write_bytes(b"\0")
    (source / "tokenizer.json").write_bytes(b"{}")
    monkeypatch.setattr(encoder.constants, "HF_HOME", str(tmp_path / "home"))
    try:
        os.symlink(source / "tokenizer.json", tmp_path / "probe")
    except OSError:
        pytest.skip("Symlinks brauchen hier Adminrechte, die CI unter Linux prüft das")
    return source


def test_downloaded_model_loads_in_onnxruntime_although_the_hub_cache_uses_symlinks(model_source, tmp_path,
                                                                                       monkeypatch):
    download, calls = fake_hub(tmp_path, model_source)
    monkeypatch.setattr(encoder, "snapshot_download", download)
    folder = encoder.model_dir()
    assert calls == [encoder.model_home()] and folder == encoder.model_home()
    session = onnxruntime.InferenceSession(str(folder / "onnx" / "model.onnx"), providers=["CPUExecutionProvider"])
    assert session.run(["Y"], {"X": np.array([1.0], dtype=np.float32)})[0].tolist() == [3.0]
    # Beim Start nur das Dateisystem, kein Hub.
    assert encoder.model_dir(local_only=True) == folder and len(calls) == 1


def test_model_dir_refuses_symlinked_files(model_source, tmp_path, monkeypatch):
    folder = encoder.model_home()
    for name in encoder.FILES:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(model_source / name, folder / name)
    with pytest.raises(FileNotFoundError, match="Symlink"):
        encoder.model_dir(local_only=True)


def test_model_dir_names_missing_files_without_asking_the_hub(tmp_path, monkeypatch):
    monkeypatch.setattr(encoder.constants, "HF_HOME", str(tmp_path))
    monkeypatch.setattr(encoder, "snapshot_download", lambda *a, **k: pytest.fail("Hub gefragt"))
    with pytest.raises(FileNotFoundError, match="tokenizer.json fehlt in"):
        encoder.model_dir(local_only=True)
