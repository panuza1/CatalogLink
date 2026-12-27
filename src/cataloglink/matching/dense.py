import hashlib
from pathlib import Path
from threading import Lock

import numpy as np

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_FILES = (
    "config.json",
    "config_sentence_transformers.json",
    "modules.json",
    "sentence_bert_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
    "1_Pooling/config.json",
    "model.safetensors",
)


class DenseEncoder:
    def __init__(self, model_dir: Path, *, device: str = "cpu") -> None:
        import torch
        from sentence_transformers import SentenceTransformer

        self.hashes = {}
        for name in MODEL_FILES:
            with (model_dir / name).open("rb") as source:
                self.hashes[name] = hashlib.file_digest(source, "sha256").hexdigest()
        self.runtime = str(torch.__version__)
        self.device = device
        if device == "cpu":
            torch.set_num_threads(1)
        self.model = SentenceTransformer(
            str(model_dir.resolve()), device=device, local_files_only=True
        )
        self.model.max_seq_length = 128
        self.cache: dict[str, np.ndarray] = {}
        self._lock = Lock()

    def encode(self, texts: list[str]) -> np.ndarray:
        with self._lock:
            return self._encode(texts)

    def _encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 384), dtype=np.float32)
        if len(self.cache) + len(texts) > 24_000:
            self.cache.clear()
        missing = list(dict.fromkeys(text for text in texts if text not in self.cache))
        if missing:
            encoded = self.model.encode(
                missing,
                batch_size=8 if self.device != "cpu" else 32,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            self.cache.update(zip(missing, encoded, strict=True))
        return np.stack([self.cache[key] for key in texts]).astype(np.float32, copy=False)

    def clear(self) -> None:
        with self._lock:
            self.cache.clear()
