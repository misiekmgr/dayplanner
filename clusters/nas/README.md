# clusters/nas — stan klastra K3s zarządzany przez Flux

`flux bootstrap` (patrz docs/ROADMAP.md, Faza 2) tworzy tu katalog `flux-system/`.
Pozostałe pliki opisują, co Flux ma wdrożyć:

| Plik | Faza | Co robi |
|---|---|---|
| namespaces.yaml | 2 | namespaces `dev`, `prod` |
| dayplanner-dev.yaml / dayplanner-prod.yaml | 2 / 4 | Flux Kustomization → `k8s/overlays/*` |
| image-automation.yaml | 2 / 4 | nowy obraz `main-*` → commit do overlay dev; tag `v*` → overlay prod |
| policies.yaml | 5 | polityki Kyverno z `k8s/policies/` (wymaga zainstalowanego Kyverno) |

Pliki z fazy późniejszej trzymaj poza `kustomization.yaml` (patrz niżej), dopóki nie dojdziesz do danej fazy.
