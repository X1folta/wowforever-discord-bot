"""bge-m3 als ONNX-Modell, ein Weg für Ingest und Suche (ADR-039).

DirectML, wenn vorhanden (Windows mit GPU), sonst CPU. CLS-Pooling, L2-Norm und 8192 Token wie bisher mit Torch.
Aufruf als Modul lädt die Revision nach HF_HOME/bge-m3/<Revision> und prüft die Hashes, --check prüft nur die Dateien.
"""

import argparse
import hashlib
import logging
import threading
from pathlib import Path

import numpy as np
import onnxruntime
from huggingface_hub import constants, snapshot_download
from tokenizers import Tokenizer

log = logging.getLogger(__name__)

MODEL = "BAAI/bge-m3"
# Fester Stand des Hugging-Face-Repos. Ein anderer Stand braucht eine Neueinbettung aller Vektoren.
REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
# Eintrag in source_versions: mit welchem Stand die Vektoren im Index entstanden sind.
SOURCE = "model:bge-m3"
INDEX_REVISION_SQL = f"SELECT version FROM source_versions WHERE source = '{SOURCE}'"
DIM = 1024
MAX_TOKENS = 8192
BATCH = 32
# Aufgefüllte Token pro Batch. 4 x 8192 sprengt DirectML auf der 7900 XTX, auf der CPU wären es rund 17 GB.
BATCH_TOKENS = 2 * MAX_TOKENS
# SHA-256 der benötigten Dateien in REVISION.
FILES = {
    "onnx/model.onnx": "f84251230831afb359ab26d9fd37d5936d4d9bb5d1d5410e66442f630f24435b",
    "onnx/model.onnx_data": "1eebfb28493f67bba03ce0ef64bfdc7fc5a3bd9d7493f818bb1d78cd798416b4",
    "onnx/Constant_7_attr__value": "cdf16f72c5d07b36484056e601ed9687f78477e5d85cee85a34f2406b7fb5906",
    "tokenizer.json": "21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08",
}


def revision_warning(index_revision: str | None) -> str | None:
    """Hinweis für Log und Report-Kanal, wenn der Index nicht vom Modell des Bots stammt."""
    if index_revision == REVISION:
        return None
    found = f"bge-m3 {index_revision[:7]}" if index_revision else "keine Modellrevision"
    return (
        f"Der Suchindex nennt {found}, der Bot bettet mit bge-m3 {REVISION[:7]} ein. Die Suche kann danebenliegen, "
        "bis Wissens-Dump und Code zusammenpassen (DEPLOY.md)."
    )


def model_home() -> Path:
    # Eigener Ordner statt Hub-Cache: Dort sind die Dateien Symlinks in blobs/, und onnxruntime 1.24 lehnt
    # externe Daten ab, deren aufgelöster Pfad aus dem Modellordner führt.
    return Path(constants.HF_HOME) / "bge-m3" / REVISION


def model_dir(local_only: bool = False) -> Path:
    """Ordner mit echten Dateien. local_only prüft nur das Dateisystem, ohne Hub und Netz."""
    folder = model_home()
    if not local_only:
        snapshot_download(MODEL, revision=REVISION, allow_patterns=list(FILES), local_dir=folder)
    missing = [name for name in FILES if not (folder / name).is_file()]
    if missing:
        raise FileNotFoundError(f"{', '.join(missing)} fehlt in {folder}")
    linked = [name for name in FILES if (folder / name).is_symlink()]
    if linked:
        raise FileNotFoundError(f"{', '.join(linked)} in {folder} ist ein Symlink, onnxruntime braucht echte Dateien")
    return folder


def verify(folder: Path) -> None:
    for name, expected in FILES.items():
        digest = hashlib.sha256()
        with open(folder / name, "rb") as file:
            while block := file.read(1 << 20):
                digest.update(block)
        if digest.hexdigest() != expected:
            raise SystemExit(f"{name}: SHA-256 {digest.hexdigest()} statt {expected}")


def load_tokenizer(folder: Path) -> Tokenizer:
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=MAX_TOKENS)
    return tokenizer


def batches(lengths: list[int]) -> list[list[int]]:
    """Positionen nach Tokenzahl sortiert, sonst bläst ein langer Text den ganzen Batch auf."""
    result: list[list[int]] = []
    for i in sorted(range(len(lengths)), key=lambda i: lengths[i]):
        # Sortiert, also bestimmt der neue Text die Breite des Batches.
        if result and len(result[-1]) < BATCH and (len(result[-1]) + 1) * lengths[i] <= BATCH_TOKENS:
            result[-1].append(i)
        else:
            result.append([i])
    return result


def providers(device_id: int) -> list:
    if "DmlExecutionProvider" in onnxruntime.get_available_providers():
        return [("DmlExecutionProvider", {"device_id": device_id}), "CPUExecutionProvider"]
    return ["CPUExecutionProvider"]


class Encoder:
    def __init__(self, tokenizer: Tokenizer, session) -> None:
        self.tokenizer = tokenizer
        self.session = session
        self.pad_id = tokenizer.token_to_id("<pad>")
        self.provider = session.get_providers()[0]
        self.inputs = {item.name for item in session.get_inputs()}
        # DirectML erlaubt nur einen Run zur Zeit pro Session, Bot-Anfragen kommen aus mehreren Threads.
        self.lock = threading.Lock()

    @classmethod
    def from_folder(cls, folder: Path, device_id: int = 0) -> "Encoder":
        session = onnxruntime.InferenceSession(str(folder / "onnx" / "model.onnx"), providers=providers(device_id))
        return cls(load_tokenizer(folder), session)

    def encode(self, texts: list[str]) -> np.ndarray:
        ids = [encoding.ids for encoding in self.tokenizer.encode_batch(texts)]
        vectors = np.zeros((len(texts), DIM), dtype=np.float32)
        for positions in batches([len(row) for row in ids]):
            # Rechts aufgefüllt wie beim Hugging-Face-Tokenizer, die Maske blendet das Auffüllen aus.
            width = max(len(ids[i]) for i in positions)
            feed = {
                "input_ids": np.full((len(positions), width), self.pad_id, dtype=np.int64),
                "attention_mask": np.zeros((len(positions), width), dtype=np.int64),
            }
            for row, i in enumerate(positions):
                feed["input_ids"][row, : len(ids[i])] = ids[i]
                feed["attention_mask"][row, : len(ids[i])] = 1
            with self.lock:
                tokens = self.session.run(["token_embeddings"], {k: v for k, v in feed.items() if k in self.inputs})[0]
            vectors[positions] = tokens[:, 0]
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


_lock = threading.Lock()
_encoder: Encoder | None = None


def load(device_id: int = 0, local_only: bool = False) -> Encoder:
    """Einmal pro Prozess, spätere Aufrufe bekommen dieselbe Instanz."""
    global _encoder
    with _lock:
        if _encoder is None:
            _encoder = Encoder.from_folder(model_dir(local_only), device_id)
            log.info("bge-m3 %s über %s", REVISION[:7], _encoder.provider)
        return _encoder


def embed(texts: list[str]) -> np.ndarray:
    return load().encode(texts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="nur prüfen, ob die Dateien der Revision vorliegen")
    args = parser.parse_args()
    try:
        folder = model_dir(local_only=args.check)
    except Exception as error:
        raise SystemExit(f"bge-m3 {REVISION[:7]} fehlt: {error}") from error
    if not args.check:
        verify(folder)
    print(f"bge-m3 {REVISION[:7]} liegt in {folder}")


if __name__ == "__main__":
    main()
