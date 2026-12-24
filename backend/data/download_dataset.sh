#!/bin/sh
# AG News: provided for research / non-commercial use (see the readme in the download).
set -e
cd "$(dirname "$0")"
tmp=$(mktemp -d)
git clone -q --depth 1 https://github.com/mhjabreel/CharCnn_Keras "$tmp/r"
mkdir -p ag_news_csv && cp "$tmp"/r/data/ag_news_csv/*.csv "$tmp"/r/data/ag_news_csv/*.txt ag_news_csv/
rm -rf "$tmp"
