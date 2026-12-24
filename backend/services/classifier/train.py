"""Train the first model from the command line: python -m services.classifier.train"""
import argparse
import json

from . import model

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    print(json.dumps(model.train(epochs=a.epochs, limit=a.limit), indent=1))
