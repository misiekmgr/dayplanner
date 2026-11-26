#!/usr/bin/env bash
# Uruchom WEWNĄTRZ VM (Ubuntu Server 24.04 w Synology Virtual Machine Manager, 2 vCPU / 4 GB RAM).
# Dlaczego VM, a nie K3s bezpośrednio na DSM: jądro DSM nie ma części modułów netfilter/cgroup,
# których wymagają K3s i NetworkPolicy, a aktualizacje DSM potrafią je zepsuć.
set -euo pipefail

# Domyślnie kanał "stable". Do powtarzalnych instalacji przypnij wersję: K3S_VERSION=v1.xx.y+k3s1
TLS_SAN="${TLS_SAN:-k3s.home.lan}"
if [ -n "${K3S_VERSION:-}" ]; then export INSTALL_K3S_VERSION="$K3S_VERSION"; else export INSTALL_K3S_CHANNEL=stable; fi

curl -sfL https://get.k3s.io | sh -s - server \
  --tls-san "$TLS_SAN" \
  --write-kubeconfig-mode 600 \
  --secrets-encryption \
  --kube-apiserver-arg=audit-log-path=/var/log/k3s-audit.log \
  --kube-apiserver-arg=audit-log-maxsize=50
# Traefik (Ingress) i ServiceLB zostają włączone: Traefik słucha na 80/443 IP tej VM,
# więc nie ma konfliktu z DSM ani żonglowania NodePortami.

sudo k3s kubectl wait --for=condition=Ready node --all --timeout=120s
sudo k3s kubectl get nodes -o wide
echo
echo "Kubeconfig dla WSL (admin):"
echo "  scp <user>@k3s.home.lan:/etc/rancher/k3s/k3s.yaml ~/.kube/config   # skopiuj jako root/sudo"
echo "  sed -i 's/127.0.0.1/k3s.home.lan/' ~/.kube/config && chmod 600 ~/.kube/config"
