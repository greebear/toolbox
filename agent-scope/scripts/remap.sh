#!/bin/sh
# 将源文件位置映射为固定路径，避免发行程序包含个人目录。
set -eu
exec "$@" "--remap-path-prefix=$HOME=/build/home" \
    "--remap-path-prefix=${CARGO_HOME:-$HOME/.cargo}=/build/cargo" \
    "--remap-path-prefix=${RUSTUP_HOME:-$HOME/.rustup}=/build/rustup" \
    "--remap-path-prefix=$PWD=/build/source"
