#!/bin/bash
# 在独立构建目录中套用补丁、测试并安装，不写官方 Codex 目录。
set -euo pipefail
cd "$(dirname "$0")"
root=$PWD
# shellcheck source=/dev/null
source "$root/upstream.conf"
: "${version:?missing version}" "${archive:?missing archive}" "${rev:?missing rev}"
cache="$root/.build/$version"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=0 LC_ALL=C
if [[ $(uname -s) != Darwin || $(uname -m) != arm64 ]]; then
    echo "需要 Apple Silicon Mac 和原生 ARM64 终端" >&2
    exit 1
fi
unset PYTHONOPTIMIZE
mkdir -p .build/bin
python3 -B tests/test_adapter.py
python3 -B tests/test_hosts.py
python3 -B tests/test_stats.py
python3 -B tests/test_shares.py
bin/fetch-hosts "$cache/deps"
rustc --test tests/suggestion.rs -o .build/check
.build/check
cd "$cache"
if [[ ! -f source.tar.gz ]]; then
    curl -fLsS --retry 2 "https://codeload.github.com/openai/codex/tar.gz/refs/tags/rust-v$version" -o source.tmp
    mv source.tmp source.tar.gz
fi
echo "$archive  source.tar.gz" | shasum -a 256 -c -
# 版本目录独立，维护者修订同版锁定值时必须重新准备缓存。
if [[ -f .pins && $(cat .pins) != "$archive $rev" ]]; then
    echo "源码或 V8 锁定值已变，请移走 .build/$version 后重试" >&2
    exit 1
fi
# 仅构建 CLI，不编译独立 V8 宿主。导出固定提交以免下载 Chromium 子模块。
if [[ ! -f v8/Cargo.toml ]]; then
    for checkout in "$HOME"/.cargo/git/checkouts/rusty_v8-*/"${rev:0:7}"; do
        if [[ -d "$checkout" ]] && [[ $(git -C "$checkout" rev-parse HEAD) == "$rev" ]]; then
            mkdir -p v8
            git -C "$checkout" archive "$rev" | tar xf - -C v8
            break
        fi
    done
fi
if [[ ! -f v8/Cargo.toml ]]; then
    git init -q v8
    git -C v8 fetch --depth=1 https://github.com/openai-oss-forks/rusty_v8.git "$rev"
    git -C v8 checkout --detach "$rev"
fi
if [[ ! -f src/.ready ]]; then
    mkdir -p src
    tar xzf source.tar.gz -C src --strip-components=1
    sed -i '' 's|^v8 = { git = .*|v8 = { path = "../../v8" }|' src/codex-rs/Cargo.toml
    touch src/.ready
fi
printf '%s %s\n' "$archive" "$rev" >.pins
# 每次从校验过的归档读取原始接入点，不依赖上次生成的补丁或备份。
mkdir -p original
tar xzf source.tar.gz -C original --strip-components=3 \
    "codex-rust-v$version/codex-rs/tui/src"
python3 -B "$root/adapter.py" original/src src/codex-rs/tui/src
cd src/codex-rs
export RUSTC_WRAPPER="$root/bin/rustc-link"
CODEX_SUGGEST_LLD="$(rustc --print sysroot)/lib/rustlib/aarch64-apple-darwin/bin/gcc-ld/ld64.lld"
export CODEX_SUGGEST_LLD
# 关闭跨 crate 链接时优化，保留 Release 优化和官方更新检查。
if [[ ${1:-} == --prepare-only ]]; then
    echo "补丁与依赖准备完成，尚未编译。"
    exit 0
fi
export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_DEBUG=0
cargo build --release -j 3 -p codex-cli --bin codex
cd "$root"
stage=$(mktemp -d "$root/.build/candidate.XXXXXX")
mkdir -p "$stage/bin" "$stage/.build/bin"
cp bin/codex-suggest "$stage/bin/"
cp stats.py upgrade.py "$stage/"
for host in codex-code-mode-host codex-exec-server; do
    cp "$cache/deps/$host" "$stage/.build/bin/"
done
cp "$cache/src/codex-rs/target/release/codex" "$stage/.build/bin/codex"
export SUGGEST_TEST_BIN="$stage/bin/codex-suggest"
"$SUGGEST_TEST_BIN" --version
python3 -B tests/test_update.py
python3 -B tests/test_terminal.py
# 只有所有检查通过后才替换启动文件，运行中的会话仍使用原二进制。
for host in codex-code-mode-host codex-exec-server codex; do
    mv "$stage/.build/bin/$host" ".build/bin/$host"
done
.build/bin/codex --version
