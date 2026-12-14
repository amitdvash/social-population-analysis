"""Tiny stand-ins for the two models, written in the models folder's layout.

A fake model is a real ONNX file, a real tokenizer.json and a config.json. Its logits are a
linear map of the mean embedding of the tokens the attention mask keeps, so they change
with the tokens, with the padding, with the mask and with the row order.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper
from tokenizers import Tokenizer, models, pre_tokenizers, processors

from src.emotions.constants import EMOTIONS_MODEL, SENTIMENT_MODEL, ModelSpec

WORDS = ["w1", "w2", "w3", "w4", "w5", "w6", "http", "@user", "hello", "world"]
VOCAB = {"[PAD]": 0, "[UNK]": 1, "[CLS]": 2, "[SEP]": 3, **{w: i + 4 for i, w in enumerate(WORDS)}}
DIM = 6


@dataclass(frozen=True)
class FakeModel:
    spec: ModelSpec
    embeddings: np.ndarray
    weights: np.ndarray
    bias: np.ndarray

    def expected(self, text: str) -> np.ndarray:
        """The probabilities of one text, worked out token by token with numpy."""
        tokenizer = _tokenizer()
        tokenizer.enable_truncation(self.spec.max_length)
        tokens = tokenizer.encode(text).ids
        logits = self.embeddings[tokens].mean(axis=0) @ self.weights + self.bias
        if self.spec.activation == "sigmoid":
            return (1 / (1 + np.exp(-logits))).astype(np.float32)
        exp = np.exp(logits - logits.max())
        return (exp / exp.sum()).astype(np.float32)


def _tokenizer() -> Tokenizer:
    tokenizer = Tokenizer(models.WordLevel(VOCAB, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.WhitespaceSplit()
    tokenizer.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]",
        special_tokens=[("[CLS]", VOCAB["[CLS]"]), ("[SEP]", VOCAB["[SEP]"])],
    )
    return tokenizer


def write_fake_model(
    models_dir: Path, spec: ModelSpec, *, labels: tuple[str, ...] | None = None, seed: int
) -> FakeModel:
    """Write a fake of `spec` into `models_dir`; `labels` overrides what config.json says."""
    rng = np.random.default_rng(seed)
    num_labels = len(spec.labels)
    model = FakeModel(
        spec=spec,
        embeddings=rng.normal(size=(len(VOCAB), DIM)).astype(np.float32),
        weights=rng.normal(scale=2.0, size=(DIM, num_labels)).astype(np.float32),
        bias=rng.normal(size=num_labels).astype(np.float32),
    )
    folder = models_dir / spec.repository / spec.revision
    (folder / "onnx").mkdir(parents=True)
    id2label = {str(i): label for i, label in enumerate(labels or spec.labels)}
    config = {"id2label": id2label, "pad_token_id": VOCAB["[PAD]"]}
    (folder / "config.json").write_text(json.dumps(config), encoding="utf-8")
    _tokenizer().save(str(folder / "tokenizer.json"))
    onnx.save(_graph(model), str(folder / "onnx" / "model.onnx"))
    return model


def _graph(model: FakeModel) -> onnx.ModelProto:
    nodes = [
        helper.make_node("Gather", ["embeddings", "input_ids"], ["vectors"], axis=0),
        helper.make_node("Cast", ["attention_mask"], ["mask"], to=TensorProto.FLOAT),
        helper.make_node("Unsqueeze", ["mask", "last_axis"], ["mask3"]),
        helper.make_node("Mul", ["vectors", "mask3"], ["kept"]),
        helper.make_node("ReduceSum", ["kept", "token_axis"], ["total"], keepdims=0),
        helper.make_node("ReduceSum", ["mask", "token_axis"], ["count"], keepdims=1),
        helper.make_node("Div", ["total", "count"], ["mean"]),
        helper.make_node("MatMul", ["mean", "weights"], ["projected"]),
        helper.make_node("Add", ["projected", "bias"], ["logits"]),
    ]
    initializers = [
        numpy_helper.from_array(model.embeddings, "embeddings"),
        numpy_helper.from_array(model.weights, "weights"),
        numpy_helper.from_array(model.bias, "bias"),
        numpy_helper.from_array(np.array([2], dtype=np.int64), "last_axis"),
        numpy_helper.from_array(np.array([1], dtype=np.int64), "token_axis"),
    ]
    inputs = [
        helper.make_tensor_value_info(name, TensorProto.INT64, ["batch", "tokens"])
        for name in ("input_ids", "attention_mask")
    ]
    outputs = [
        helper.make_tensor_value_info("logits", TensorProto.FLOAT, ["batch", len(model.bias)])
    ]
    graph = helper.make_graph(nodes, "fake", inputs, outputs, initializers)
    proto = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    proto.ir_version = 8
    onnx.checker.check_model(proto)
    return proto


def write_fake_models(models_dir: Path) -> tuple[FakeModel, FakeModel]:
    return (
        write_fake_model(models_dir, SENTIMENT_MODEL, seed=1),
        write_fake_model(models_dir, EMOTIONS_MODEL, seed=2),
    )
