#!/bin/sh
set -eu

install_cli() {
  releases=https://github.com/eaitimes/eaitimes-knowledge/releases
  latest=$(curl -fsSIL --retry 3 -o /dev/null -w '%{url_effective}' "$releases/latest?install_check=$(date +%s)")
  version=${latest##*/}
  if ! printf '%s\n' "$version" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$'; then
    echo 'Could not determine the latest CLI release.' >&2; return 1
  fi
  case "$(uname -s)" in
    Darwin) platform=macos ;;
    Linux) platform=linux ;;
    *) echo 'Use the Windows ZIP from GitHub Releases.' >&2; return 1 ;;
  esac
  case "$(uname -m)" in
    arm64|aarch64) arch=arm64 ;;
    x86_64|amd64) arch=x64 ;;
    *) echo 'Unsupported CPU architecture.' >&2; return 1 ;;
  esac
  archive="knowledge-cli-$version-$platform-$arch.tar.gz"
  base="$releases/download/$version"
  destination=${KNOWLEDGE_INSTALL_DIR:-"$HOME/.local/bin"}
  tmp=$(mktemp -d)
  staged=''
  trap 'rm -rf "$tmp"; if [ -n "$staged" ]; then rm -f "$staged"; fi' EXIT
  curl -fsSL --retry 3 "$base/$archive" -o "$tmp/$archive"
  curl -fsSL --retry 3 "$base/SHA256SUMS.txt" -o "$tmp/sums"
  expected=$(awk -v f="$archive" '$2 == f {print $1}' "$tmp/sums")
  if command -v sha256sum >/dev/null 2>&1; then
    actual=$(sha256sum "$tmp/$archive")
  else
    actual=$(shasum -a 256 "$tmp/$archive")
  fi
  if [ "$expected" != "${actual%% *}" ]; then
    echo 'Archive checksum verification failed.' >&2; return 1
  fi
  tar -xzf "$tmp/$archive" -C "$tmp" knowledge-cli
  mkdir -p "$destination"
  staged=$(mktemp "$destination/.knowledge-cli.XXXXXX")
  install -m 755 "$tmp/knowledge-cli" "$staged"
  "$staged" --help >/dev/null
  mv -f "$staged" "$destination/knowledge-cli"
  staged=''
  printf 'Installed %s to %s/knowledge-cli\n' "$version" "$destination"
  case ":$PATH:" in
    *":$destination:"*) ;;
    *) printf 'Add %s to your PATH to run knowledge-cli by name.\n' "$destination" ;;
  esac
}

install_cli
