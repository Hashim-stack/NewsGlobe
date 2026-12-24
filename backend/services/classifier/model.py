"""TensorFlow text CNN: tokenizer, training with held-out evaluation, inference."""
import csv
import datetime as dt
import json
import os
import re
import warnings

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import numpy as np

from common.config import BACKEND, env, model_dir

LABELS = ["world", "sports", "business", "technology"]  # AG News class ids 1..4
SEQ_LEN, VOCAB = 64, 30000
TOKEN = re.compile(r"[a-z]+|\d+|[$€£₹%]")


def tokens(text):
    return TOKEN.findall(text.lower().replace("\\", " "))


def encode(texts, vocab):
    out = np.zeros((len(texts), SEQ_LEN), dtype="int32")
    for i, t in enumerate(texts):
        ids = [vocab.get(w, 1) for w in tokens(t)[:SEQ_LEN]]
        out[i, :len(ids)] = ids
    return out


def dataset_dir():
    return env("DATASET_DIR", str(BACKEND / "data" / "ag_news_csv"))


def read_csv(name):
    texts, labels = [], []
    with open(os.path.join(dataset_dir(), name), newline="", encoding="utf-8") as f:
        for label, title, desc in csv.reader(f):
            texts.append(f"{title} {desc}")
            labels.append(int(label) - 1)
    return texts, np.array(labels)


def evaluate(y, pred):
    n = len(LABELS)
    cm = np.zeros((n, n), dtype=int)
    for a, b in zip(y, pred):
        cm[a, b] += 1
    per_class = {}
    for i, label in enumerate(LABELS):
        p = cm[i, i] / max(cm[:, i].sum(), 1)
        r = cm[i, i] / max(cm[i].sum(), 1)
        per_class[label] = {"precision": round(float(p), 4), "recall": round(float(r), 4),
                            "f1": round(float(2 * p * r / max(p + r, 1e-9)), 4), "support": int(cm[i].sum())}
    return {"accuracy": round(float(np.trace(cm) / cm.sum()), 4),
            "macro_f1": round(float(np.mean([c["f1"] for c in per_class.values()])), 4),
            "per_class": per_class, "confusion_matrix": cm.tolist(), "labels": LABELS}


def train(corrections=(), epochs=3, limit=None):
    """Train a new version. `corrections` are (text, label_slug) pairs reviewed by admins (training only)."""
    import tensorflow as tf
    from tensorflow.keras import layers

    tf.keras.utils.set_random_seed(42)
    texts, y = read_csv("train.csv")
    order = np.random.permutation(len(texts))[:limit]
    texts, y = [texts[i] for i in order], y[order]
    usable = [(t, LABELS.index(c)) for t, c in corrections if c in LABELS]
    counts = {}
    for t in texts:
        for w in tokens(t):
            counts[w] = counts.get(w, 0) + 1
    words = sorted(counts, key=counts.get, reverse=True)[:VOCAB - 2]
    vocab = {w: i + 2 for i, w in enumerate(words)}

    n_val = max(len(texts) // 20, 1)
    tr_texts = texts[n_val:] + [t for t, _ in usable] * 5
    tr_y = np.concatenate([y[n_val:], np.array([c for _, c in usable] * 5, dtype=int)])
    xtr, xval = encode(tr_texts, vocab), encode(texts[:n_val], vocab)

    inp = layers.Input((SEQ_LEN,), dtype="int32")
    emb = layers.SpatialDropout1D(0.2)(layers.Embedding(VOCAB, 96)(inp))
    pools = [layers.GlobalMaxPooling1D()(layers.Conv1D(96, k, activation="relu", padding="same")(emb))
             for k in (2, 3, 4)]
    h = layers.Dropout(0.5)(layers.Dense(128, activation="relu")(layers.Concatenate()(pools)))
    model = tf.keras.Model(inp, layers.Dense(len(LABELS), activation="softmax")(h))
    model.compile("adam", "sparse_categorical_crossentropy", metrics=["accuracy"])
    model.fit(xtr, tr_y, validation_data=(xval, y[:n_val]), epochs=epochs, batch_size=256, verbose=2,
              callbacks=[tf.keras.callbacks.EarlyStopping(patience=1, restore_best_weights=True)])

    test_texts, test_y = read_csv("test.csv")
    pred = model.predict(encode(test_texts, vocab), batch_size=512, verbose=0).argmax(1)
    metrics = evaluate(test_y, pred)
    metrics.update({"dataset": "AG News (held-out test split)", "test_samples": len(test_texts),
                    "train_samples": len(tr_texts), "admin_corrections": len(usable)})
    now = dt.datetime.now(dt.timezone.utc)
    version = "cnn-" + now.strftime("%Y%m%d-%H%M%S")
    path = model_dir() / version
    path.mkdir(parents=True)
    tf.keras.Model(inp, model.output).save(path / "model.keras")  # weights only, no optimizer state
    (path / "vocab.json").write_text(json.dumps(words))
    export_weights(model, path / "weights.npz")
    meta = {"version": version, "trained_at": now.isoformat(), "metrics": metrics}
    (path / "meta.json").write_text(json.dumps(meta, indent=1))
    return meta


# Harmless Keras notice about how the saved model lists its single input.
warnings.filterwarnings("ignore", message="The structure of `inputs`")


def export_weights(model, path):
    """Save the plain arrays so predictions can run without TensorFlow (about 700 MB less memory)."""
    from tensorflow.keras import layers

    found = {}
    emb = next(l for l in model.layers if isinstance(l, layers.Embedding))
    found["emb"] = emb.get_weights()[0]
    for conv in (l for l in model.layers if isinstance(l, layers.Conv1D)):
        found[f"conv{conv.kernel_size[0]}_w"], found[f"conv{conv.kernel_size[0]}_b"] = conv.get_weights()
    hidden, out = (l for l in model.layers if isinstance(l, layers.Dense))
    found["hidden_w"], found["hidden_b"] = hidden.get_weights()
    found["out_w"], found["out_b"] = out.get_weights()
    np.savez(path, **found)


def forward(w, ids):
    """The same network as in train(), without the training-only dropout layers."""
    x = w["emb"][ids]  # (batch, SEQ_LEN, 96)
    pools = []
    for k in (2, 3, 4):
        left = (k - 1) // 2  # "same" padding
        padded = np.pad(x, ((0, 0), (left, k - 1 - left), (0, 0)))
        out = sum(padded[:, j:j + x.shape[1]] @ w[f"conv{k}_w"][j] for j in range(k))
        pools.append(np.maximum(out + w[f"conv{k}_b"], 0).max(axis=1))
    h = np.maximum(np.concatenate(pools, axis=1) @ w["hidden_w"] + w["hidden_b"], 0)
    z = h @ w["out_w"] + w["out_b"]
    z = np.exp(z - z.max(axis=1, keepdims=True))
    return z / z.sum(axis=1, keepdims=True)


class Classifier:
    def __init__(self, version):
        path = model_dir() / version
        self.version = version
        if not (path / "weights.npz").exists():  # a model trained before weights.npz existed
            import tensorflow as tf

            export_weights(tf.keras.models.load_model(path / "model.keras"), path / "weights.npz")
        with np.load(path / "weights.npz") as f:
            self.weights = dict(f)
        self.vocab = {w: i + 2 for i, w in enumerate(json.loads((path / "vocab.json").read_text()))}

    def predict(self, texts):
        ids = encode(texts, self.vocab)
        probs = np.concatenate([forward(self.weights, ids[i:i + 64]) for i in range(0, len(ids), 64)])
        return [{"category": LABELS[int(p.argmax())], "confidence": float(p.max())} for p in probs]
