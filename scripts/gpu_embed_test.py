"""Prüft bge-m3 per DirectML auf Tempo und Gleichheit zu den CPU-Vektoren. Schreibt nichts in die DB."""

import time
from pathlib import Path

import numpy as np
import onnxruntime
from huggingface_hub import snapshot_download
from sentence_transformers import SentenceTransformer
from transformers import AutoTokenizer

MODEL = "BAAI/bge-m3"
BATCH_SIZE = 32
MIN_COSINE = 0.999
# Gemischt und unterschiedlich lang, wie die späteren Wiki-Abschnitte.
BASE = [
    "Quest: Klaue von Scharfkralle. Bringt die Klaue zu Senani Thunderheart.",
    "The Molten Core is a raid dungeon located within Blackrock Mountain, home to Ragnaros the Firelord.",
    "Das Schlingendorntal ist eine Zone auf den Östlichen Königreichen. " * 8,
    "Warlocks can summon demons and use shadow magic to weaken their enemies over time. " * 25,
]
TEXTS = (BASE * 64)[:256]


class OnnxEncoder:
    """Direkt über ONNX Runtime, optimum-onnx verträgt sich nicht mit sentence-transformers 6."""

    def __init__(self, max_length: int):
        folder = Path(snapshot_download(MODEL, allow_patterns=["onnx/*", "*.json", "*.model", "*.txt"]))
        self.max_length = max_length
        self.tokenizer = AutoTokenizer.from_pretrained(folder)
        self.session = onnxruntime.InferenceSession(
            str(folder / "onnx" / "model.onnx"),
            # Gerät 0 ist hier die 7900 XTX, Gerät 1 die viel langsamere Grafik im Prozessor.
            providers=[("DmlExecutionProvider", {"device_id": 0}), "CPUExecutionProvider"],
        )
        self.inputs = {item.name for item in self.session.get_inputs()}

    def encode(self, texts: list[str]) -> np.ndarray:
        parts = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = self.tokenizer(
                texts[start : start + BATCH_SIZE],
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="np",
            )
            feed = {name: value.astype(np.int64) for name, value in batch.items() if name in self.inputs}
            output = self.session.run(None, feed)[0]
            # bge-m3 nutzt das erste Token als Satzvektor.
            parts.append(output[:, 0] if output.ndim == 3 else output)
        vectors = np.concatenate(parts)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def main() -> None:
    print("ONNX-Provider:", onnxruntime.get_available_providers())
    cpu = SentenceTransformer(MODEL, device="cpu")
    print("Module:", [type(module).__name__ for module in cpu], "max_seq_length:", cpu.max_seq_length)

    gpu = OnnxEncoder(cpu.max_seq_length)
    print("Tatsächlich aktiv:", gpu.session.get_providers())
    print("Ausgaben:", [(item.name, item.shape) for item in gpu.session.get_outputs()])

    reference = cpu.encode(BASE, batch_size=BATCH_SIZE, normalize_embeddings=True)
    candidate = gpu.encode(BASE)
    cosine = (reference * candidate).sum(axis=1)
    print("Dimensionen:", candidate.shape[1], "Kosinus zu CPU:", [round(float(v), 5) for v in cosine])

    # Beide bekommen dieselben Texte, sonst ist der Faktor wertlos.
    sample = TEXTS[:BATCH_SIZE]
    started = time.monotonic()
    cpu.encode(sample, batch_size=BATCH_SIZE, normalize_embeddings=True)
    cpu_rate = len(sample) / (time.monotonic() - started)

    gpu.encode(sample)  # Der erste Lauf baut Puffer auf und würde das Tempo verfälschen.
    started = time.monotonic()
    gpu.encode(TEXTS)
    gpu_rate = len(TEXTS) / (time.monotonic() - started)

    print(f"CPU: {cpu_rate:.1f} Texte/s, GPU: {gpu_rate:.1f} Texte/s, Faktor {gpu_rate / cpu_rate:.1f}")
    print("ERGEBNIS:", "GLEICH" if cosine.min() >= MIN_COSINE else "ABWEICHUNG, nicht zum Mischen geeignet")


if __name__ == "__main__":
    main()
