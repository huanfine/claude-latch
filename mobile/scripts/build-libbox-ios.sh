#!/bin/bash
# 构建 iOS 版 Libbox.xcframework 并放到 ios/Vendor/（已被 .gitignore 排除，不进 git）。
# 版本锁定 sing-box v1.13.21：与参考客户端 sing-box-for-apple stable 同版本，PlatformInterface 协议才逐方法对得上。
# 依赖：Go（GOTOOLCHAIN=auto 会自动取 go.mod 要求的 1.24.7）、Xcode 命令行工具、可访问 GitHub 与 Go 模块代理。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TC="$ROOT/.toolchain"
VER="${SING_BOX_VERSION:-v1.13.21}"
SRC="$TC/src/sing-box-1.13"
REF="$TC/src/sing-box-for-apple"
OUT="$ROOT/ios/Vendor/Libbox.xcframework"

mkdir -p "$TC/src" "$TC/gopath/bin" "$TC/gomodcache" "$TC/gocache"

if [ ! -d "$SRC/.git" ]; then
  git clone --depth 1 --branch "$VER" https://github.com/SagerNet/sing-box.git "$SRC"
fi
if [ ! -d "$REF/.git" ]; then
  git clone --depth 1 --branch stable https://github.com/SagerNet/sing-box-for-apple.git "$REF"
fi

export PATH="$TC/gopath/bin:/opt/homebrew/bin:$PATH"
export GOPATH="$TC/gopath" GOMODCACHE="$TC/gomodcache" GOCACHE="$TC/gocache" GOBIN="$TC/gopath/bin"
export GOPROXY="${GOPROXY:-https://goproxy.cn,https://proxy.golang.org,direct}"
# 注意：不能留 GOTOOLCHAIN=auto —— go.mod 写 go 1.24.7，但 tailscale 依赖里的 go-json-experiment 用了 Go 1.25 才有的 reflect.TypeAssert，
# auto 会选 1.24.7 然后编译失败；固定 1.26.0（已实测可编译）。
export GOTOOLCHAIN=go1.26.0

if [ ! -x "$TC/gopath/bin/gomobile" ] || [ ! -x "$TC/gopath/bin/gobind" ]; then
  go install github.com/sagernet/gomobile/cmd/gomobile@v0.1.13
  go install github.com/sagernet/gomobile/cmd/gobind@v0.1.13
fi

cd "$SRC"
go run ./cmd/internal/build_libbox -target apple -platform ios,iossimulator

# build_libbox 会把产物挪到 ../sing-box-for-apple/Libbox.xcframework
mkdir -p "$(dirname "$OUT")"
rm -rf "$OUT"
cp -R "$REF/Libbox.xcframework" "$OUT"
echo "Libbox.xcframework -> $OUT"
