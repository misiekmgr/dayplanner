#!/usr/bin/env bash
# Instaluje w WSL wszystko, czego potrzebują serwery MCP. Uruchom: bash tools/mcp/install.sh
# Wymagania wstępne (instalujesz sam, patrz docs/ROADMAP.md, Faza 0): node (nvm), uv, docker.
set -euo pipefail

BIN="$HOME/.local/bin"
CFG="$HOME/.config/mcp"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VAULT_MCP_VERSION="${VAULT_MCP_VERSION:-0.2.0}"
mkdir -p "$BIN" "$CFG"

case "$(uname -m)" in
  x86_64) GH_ARCH=x86_64; HC_ARCH=amd64 ;;
  aarch64) GH_ARCH=arm64; HC_ARCH=arm64 ;;
  *) echo "Nieobsługiwana architektura $(uname -m)" >&2; exit 1 ;;
esac

tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT

echo "→ github-mcp-server (najnowszy release)"
curl -fsSL -o "$tmp/gh.tgz" \
  "https://github.com/github/github-mcp-server/releases/latest/download/github-mcp-server_Linux_${GH_ARCH}.tar.gz"
tar -xzf "$tmp/gh.tgz" -C "$tmp" github-mcp-server
install -m 0755 "$tmp/github-mcp-server" "$BIN/github-mcp-server"

echo "→ vault-mcp-server ${VAULT_MCP_VERSION}"
curl -fsSL -o "$tmp/vault.zip" \
  "https://releases.hashicorp.com/vault-mcp-server/${VAULT_MCP_VERSION}/vault-mcp-server_${VAULT_MCP_VERSION}_linux_${HC_ARCH}.zip"
python3 -m zipfile -e "$tmp/vault.zip" "$tmp/vault"
install -m 0755 "$tmp/vault/vault-mcp-server" "$BIN/vault-mcp-server"

echo "→ mcp-run"
install -m 0755 "$HERE/mcp-run" "$BIN/mcp-run"

if [ ! -f "$CFG/env" ]; then
  install -m 0600 "$HERE/env.example" "$CFG/env"
  echo "→ utworzono $CFG/env — uzupełnij tokeny"
fi

echo
for c in node npx uvx docker github-mcp-server vault-mcp-server; do
  printf '  %-18s %s\n' "$c" "$(command -v "$c" || echo 'BRAK')"
done
echo
echo "Test (powinien wypisać JSON z listą narzędzi):"
echo "  printf '%s\n' '{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{\"protocolVersion\":\"2025-06-18\",\"capabilities\":{},\"clientInfo\":{\"name\":\"t\",\"version\":\"0\"}}}' | mcp-run filesystem"
