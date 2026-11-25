#!/usr/bin/env bash
# Generuje ~/.kube/mcp-readonly.yaml z tokenu ServiceAccount mcp-readonly.
set -euo pipefail
OUT="${1:-$HOME/.kube/mcp-readonly.yaml}"
SERVER="$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')"
CA="$(kubectl -n kube-system get secret mcp-readonly-token -o jsonpath='{.data.ca\.crt}')"
TOKEN="$(kubectl -n kube-system get secret mcp-readonly-token -o jsonpath='{.data.token}' | base64 -d)"

umask 077
cat > "$OUT" <<EOF
apiVersion: v1
kind: Config
clusters:
  - name: k3s
    cluster:
      server: ${SERVER}
      certificate-authority-data: ${CA}
users:
  - name: mcp-readonly
    user:
      token: ${TOKEN}
contexts:
  - name: mcp-readonly
    context: {cluster: k3s, user: mcp-readonly}
current-context: mcp-readonly
EOF
echo "Zapisano $OUT"
KUBECONFIG="$OUT" kubectl auth can-i delete pods -A || true   # oczekiwane: no
