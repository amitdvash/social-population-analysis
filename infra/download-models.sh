#!/usr/bin/env bash
# Fills models/ for worker-heavy and checks it against the checksums published in each
# model repository. Offline when everything is already there. See infra/README.md.
set -euo pipefail

# Readable by uid 1000, the user the backend image runs as.
umask 022
cd "$(dirname "$0")/.."

# <repository> <revision>. Must equal SENTIMENT_MODEL and EMOTIONS_MODEL in
# backend/src/emotions/constants.py; a backend test fails when they differ.
MODELS=(
    "Horizon-Labs/multilingual-sentiment-base 527798bdff86b0e3edf1df2a61361879ca41e7ec"
    "Horizon-Labs/multilingual-emotions-base e45e74a580a979d0be0fa6e2576da93e3ce759d2"
)
FILES=(config.json tokenizer.json onnx/model.onnx)

tmp=""
trap 'rm -f "$tmp"' EXIT

# Downloads to a temporary name beside the target, so a failure leaves no partial file.
download() {
    local url=$1 target=$2
    tmp="$target.part"
    curl -fL --retry 3 -o "$tmp" "$url" || { echo "download failed: $url" >&2; exit 1; }
}

for model in "${MODELS[@]}"; do
    read -r repository revision <<< "$model"
    dir="models/$repository/$revision"
    url="https://huggingface.co/$repository/resolve/$revision"
    mkdir -p "$dir/onnx"

    if [ ! -f "$dir/SHA256SUMS" ]; then
        download "$url/SHA256SUMS" "$dir/SHA256SUMS"
        mv "$tmp" "$dir/SHA256SUMS"
    fi

    for file in "${FILES[@]}"; do
        target="$dir/$file"
        expected=$(awk -v f="$file" '{p = $2; sub(/^\*/, "", p)} p == f {print $1}' "$dir/SHA256SUMS")
        if [ -z "$expected" ]; then
            rm -f "$dir/SHA256SUMS"
            echo "$repository: $file is not in SHA256SUMS; deleted it, run the script again" >&2
            exit 1
        fi
        if [ -f "$target" ] && [ "$(sha256sum "$target" | cut -d' ' -f1)" = "$expected" ]; then
            echo "kept        $target"
            continue
        fi
        download "$url/$file" "$target"
        if [ "$(sha256sum "$tmp" | cut -d' ' -f1)" != "$expected" ]; then
            echo "$repository: $file does not match SHA256SUMS" >&2
            exit 1
        fi
        mv "$tmp" "$target"
        echo "downloaded  $target"
    done
done
# Files copied in from another machine keep their own permissions; uid 1000 must read them.
chmod -R a+rX models
echo OK
