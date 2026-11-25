# DevOps/GitOps Learning Roadmap v2 — Synology + laptop + GitHub

Wersja 2 · 25 lis 2026 · @Michał

Projekt nauki GitHub Actions i GitOps przez budowę profesjonalnego pipeline'u CI/CD dla aplikacji Python (dayplanner). Aplikacja działa na K3s na Synology DS920+, a ciężkie narzędzia na laptopie. Środowisko: Windows 11 + WSL2 (Ubuntu 24.04) + VS Code. Cel: pełny proces software delivery na dev i prod do 15 stycznia 2027.

Kod opisany w tym dokumencie leży w repozytorium `dayplanner`. Dokument zawiera kluczowe fragmenty i polecenia, a pełne pliki są w repo.

## Co zmieniło się względem v1

| Obszar | v1 | v2 | Powód |
|---|---|---|---|
| K3s | bezpośrednio na DSM | VM (Ubuntu) w Virtual Machine Manager | Jądro DSM nie ma części modułów netfilter/cgroup; flaga `--docker` wymaga cri-dockerd |
| Ingress | ingress-nginx, NodePorty 30080/30081 | Traefik wbudowany w K3s, porty 80/443 na IP VM | ingress-nginx został wycofany przez projekt Kubernetes (2026); mniej RAM, brak żonglowania portami |
| CI | self-hosted runner na NAS | GitHub-hosted runners | Publiczne repo: minuty bez limitu, zero obciążenia NAS; self-hosted runner w publicznym repo to ryzyko (PR z forka) |
| CD | `kubectl set image` z runnera (push) | Flux CD w klastrze (pull, GitOps) | Brak kubeconfigu w CI, brak ruchu przychodzącego do LAN, stan klastra = stan repo |
| Branching | Git Flow (develop/main) | trunk-based (main + krótkie feature/*) | Prostszy GitOps, brak konfliktów przy promocji, zgodne z DORA |
| Prod | push na main | git tag vX.Y.Z + zatwierdzenie w Environment `prod` | Promocja tego samego obrazu (ten sam digest), bez przebudowy |
| Podpisy | cosign z kluczem w Secrets | cosign keyless (OIDC) + weryfikacja w Kyverno | Brak kluczy do przechowywania i rotacji |
| Vault | tryb dev, token `root`, ESO przez token | tryb standalone (persistent), ESO przez Kubernetes auth | Tryb dev gubi sekrety po restarcie poda; brak statycznych tokenów |
| SonarQube | kontener na NAS (2–4 GB RAM) | SonarQube Cloud (CI) + opcjonalnie lokalnie na laptopie | NAS 8 GB nie zmieści SonarQube obok K3s |
| Monitoring | kube-prometheus-stack na NAS | Grafana Alloy na NAS → Prometheus/Loki/Grafana na laptopie | Kilkaset MB zamiast ~2 GB na NAS |
| Git server | Synology Git Server | GitHub jako jedyny remote + opcjonalny mirror-backup | Patrz sekcja „GitHub czy lokalny serwer Git” |
| Lint | flake8 + black | ruff (lint + format) | Jedno narzędzie, szybsze |
| MCP | 4 z 9 pakietów nie istnieje, 2 archiwalne; env nie przechodzi do WSL | zweryfikowane serwery + wrapper `mcp-run` | Patrz sekcja „VS Code / Claude MCP” |
| Kyverno | polityki blokowały własną aplikację | Deployment z securityContext zgodnym z politykami | `runAsNonRoot`, numeryczny UID, read-only rootfs |
| NetworkPolicy | prod wpuszczał tylko ruch z dev; blokada DNS | default-deny + ingress z Traefika + egress DNS/HTTPS | Poprzednia polityka odcinała aplikację od Ingress i DNS |
| Terminy | fazy nachodziły na siebie | fazy kolejno, bez nakładania | — |

## Architektura docelowa: NAS + laptop + GitHub

### Zasada podziału

- NAS (24/7, 8 GB RAM) uruchamia tylko to, co musi działać stale i trzyma stan: klaster K3s z aplikacją dev/prod, Flux, Vault, ESO, Kyverno, Pi-hole.
- Laptop (16 GB RAM, Docker Engine w WSL2) uruchamia ciężkie i interaktywne usługi na żądanie: Prometheus/Loki/Grafana, opcjonalny SonarQube, Ollama, serwery MCP, lokalne buildy i testy.
- GitHub (chmura, 0 MB lokalnie): repozytorium, CI (hosted runners), rejestr obrazów GHCR, SonarQube Cloud, skanowanie CVE w zakładce Security, Renovate.

### Diagram

```
                 ┌──────────────────────────── GitHub (chmura) ─────────────────────────────┐
  git push / PR  │  repo dayplanner ─► Actions (hosted runners): test, ruff, Sonar,         │
 ──────────────► │                     build, Grype, SBOM, cosign ─► GHCR (obrazy)          │
                 └────────────▲───────────────────────────────────────────▲─────────────────┘
                              │ git pull + commit tagu (deploy key)       │ pull obrazów
 ┌──── Synology DS920+ (24/7) ┼───────────────────────────────────────────┼─────────────────┐
 │  VM Ubuntu 4 GB: K3s ─ Flux ─ Traefik ─ Kyverno ─ Vault ─ ESO ─ dayplanner dev/prod       │
 │                     └─ Grafana Alloy ── remote write / log push ──┐                       │
 │  DSM Docker: Pi-hole (DNS home.lan)   [opcjonalnie Outline]       │                       │
 └───────────────────────────────────────────────────────────────────┼───────────────────────┘
 ┌──── Laptop 16 GB, WSL2 (na żądanie) ──────────────────────────────▼───────────────────────┐
 │  Docker Engine: Prometheus · Loki · Grafana · [SonarQube] · [Ollama] · app lokalnie       │
 │  VS Code + Claude Code / Claude Desktop ─ serwery MCP (k8s RO, GitHub, Vault RO, Sonar…)  │
 └───────────────────────────────────────────────────────────────────────────────────────────┘
```

### Rozmieszczenie usług i budżet RAM

| Usługa | Gdzie | RAM (ok.) | Uzasadnienie |
|---|---|---|---|
| DSM (system) | NAS | 1,2 GB | — |
| VM K3s (limit) | NAS | 4 GB | k3s ~600 MB, Traefik 100, Flux z image automation ~350, Kyverno ~350, Vault ~150, ESO ~150, Alloy ~250, aplikacja dev+prod ~400 |
| Pi-hole | NAS (Docker) | 0,1 GB | DNS musi działać zawsze |
| Outline + Postgres + Redis (opcjonalnie) | NAS (Docker) | 0,8 GB | Tylko jeśli wybierzesz wiki zamiast docs-as-code |
| Zapas NAS | — | ~1–1,8 GB | Cache plików DSM, piki |
| WSL2 (limit `.wslconfig`) | laptop | 10 GB | Windows + VS Code + przeglądarka: 6 GB |
| Prometheus + Loki + Grafana | laptop | 1,2 GB | Profil `obs` |
| SonarQube + Postgres | laptop | 2,5 GB | Profil `sonar` (opcjonalnie, CI używa Cloud) |
| Ollama (model 3–8B) | laptop | 4–6 GB | Profil `ai`; Celeron J4125 bez GPU jest na to za wolny |
| CI, GHCR, SonarQube Cloud | GitHub | 0 | Darmowe dla publicznego repo |

### Co działa, gdy laptop jest wyłączony

- Działa: aplikacja dev/prod, Flux (deploy po każdym merge), Vault/ESO, Kyverno, DNS, CI w GitHubie.
- Nie działa: dashboardy Grafany, lokalny SonarQube, Ollama, MCP. Alloy buforuje metryki i logi w WAL i wysyła je po włączeniu laptopa. Dłuższe przerwy oznaczają luki w danych, co w homelabie jest akceptowalne. Jeśli potrzebujesz ciągłości, zamień cele Alloy na darmowy tier Grafana Cloud bez zmian po stronie NAS.

### Dlaczego nie self-hosted runner

- Runner na NAS zjada RAM i CPU (build obrazu na Celeronie J4125 trwa kilka razy dłużej niż na hosted runnerze).
- W publicznym repo self-hosted runner pozwala wykonać kod z PR-a z forka w Twojej sieci LAN.
- Z Fluxem CI nie potrzebuje dostępu do klastra, więc nie ma potrzeby wpuszczać GitHuba do LAN. Klaster sam pobiera zmiany.

## GitHub czy lokalny serwer Git?

Rekomendacja: GitHub jako jedyne źródło prawdy, repozytorium publiczne. Synology Git Server możesz pominąć.

| Kryterium | GitHub (publiczne repo) | GitHub (prywatne, plan Free) | Synology Git Server / Gitea |
|---|---|---|---|
| GitHub Actions | bez limitu minut | limit miesięczny minut | brak (Gitea Actions: osobny runner na NAS) |
| Code scanning (SARIF w Security) | tak | nie (płatne GitHub Code Security) | nie |
| Environments z required reviewers | tak | nie | nie |
| Rulesets / ochrona gałęzi | tak | nie | podstawowe |
| GHCR, Renovate, SonarQube Cloud | darmowe | GHCR w limicie; Sonar Cloud płatny dla prywatnych | trzeba hostować samemu |
| Obciążenie NAS | 0 | 0 | RAM + backup |
| Wartość na rynku pracy | standard branżowy | — | niszowe |

Wniosek: dla projektu edukacyjnego publiczne repo daje za darmo wszystko, czego roadmapa wymaga. Warunek: zero sekretów w repo (pilnują tego gitleaks, detect-private-key i Vault). Prywatne adresy IP z sieci 192.168.x.x nie są tajemnicą.

Jeśli chcesz mieć lokalną kopię, nie stawiaj serwera Git, tylko backup. Nocny cron na NAS (Panel sterowania → Harmonogram zadań):

```
cd /volume1/backup/git && \
  ( [ -d dayplanner.git ] || git clone --mirror https://github.com/OWNER/dayplanner.git ) && \
  git -C dayplanner.git remote update --prune
```

Katalog objęty Hyper Backup lub snapshotami Btrfs daje lokalną kopię z historią bez utrzymywania kolejnej usługi.

## Harmonogram

| Faza | Zakres | Termin |
|---|---|---|
| 0 | Laptop: WSL2, Docker Engine, narzędzia, GitHub | 23–29 lis |
| 1 | NAS: VM + K3s, Pi-hole, kubeconfig | 30 lis – 6 gru |
| 2 | Aplikacja, CI (GitHub Actions), Flux, auto-deploy dev | 7–13 gru |
| 3 | Bezpieczeństwo: Vault, ESO, Grype, SBOM, cosign keyless | 14–22 gru |
| 4 | Prod: release przez tag, Environment, rollback, NetworkPolicy | 23 gru – 3 sty |
| 5 | Jakość i polityki: SonarQube Cloud, Kyverno | 4–9 sty |
| 6 | IaC: Terraform (GitHub + Vault), Ansible (VM + K3s) | 10–15 sty |

## Faza 0 — Laptop: WSL2, Docker, narzędzia (23–29 lis)

### Cel fazy

VS Code pracuje w WSL2, Docker Engine działa natywnie w WSL, wszystkie CLI są zainstalowane, a repo istnieje na GitHubie.

### Krok 1 — limity WSL2

Plik `laptop/wslconfig.example` ustawia 10 GB RAM i 6 vCPU dla WSL, sieć `mirrored` i automatyczne zwalnianie pamięci. Tryb `mirrored` sprawia, że usługi z WSL są widoczne w LAN pod IP laptopa (potrzebne dla Alloy → Prometheus).

```
# [WSL] kopia obecnej konfiguracji i nowa wersja z repo
cp "$WIN_HOME/.wslconfig" "$WIN_HOME/.wslconfig.bak" 2>/dev/null || true
cp laptop/wslconfig.example "$WIN_HOME/.wslconfig"

# [WSL] zapisywanie uprawnień plików na /mnt/c (chmod, bit wykonywalności)
grep -q '^\[automount\]' /etc/wsl.conf || sudo tee -a /etc/wsl.conf >/dev/null <<'EOF'

[automount]
options = "metadata,umask=022,fmask=011"
EOF
```

```
# [PowerShell admin] restart WSL i ruch przychodzący do WSL tylko na portach observability
wsl --shutdown
New-NetFirewallHyperVRule -Name "WSL-obs" -DisplayName "WSL observability" `
  -Direction Inbound -VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' `
  -Protocol TCP -LocalPorts 9090,3100,3000
```

```
# [WSL] po ponownym otwarciu terminala
free -g | head -2                          # total ≈ 9–10
mount | grep ' /mnt/c ' | grep -o metadata # opcja aktywna
ip -4 -br addr | grep 192.168.1            # w trybie mirrored WSL ma IP laptopa
```

### Krok 2 — Docker Engine w WSL (zamiast Docker Desktop)

Docker Desktop uruchamia własną dystrybucję WSL i zużywa dodatkowo ~1 GB. W tym projekcie natywny Engine w Ubuntu (systemd jest już włączony) wystarcza i jest lżejszy.

1. [przeglądarka/Windows] Docker Desktop → Settings → General → odznacz „Start Docker Desktop when you sign in”, potem ikona w zasobniku → Quit Docker Desktop.
2. Zainstaluj Engine:

```
# [WSL]
sudo apt-get update && sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
sudo systemctl enable --now docker
# dla SonarQube (profil sonar na laptopie)
echo 'vm.max_map_count=524288' | sudo tee /etc/sysctl.d/99-sonar.conf && sudo sysctl --system
```

```
# [PowerShell admin] restart WSL, żeby zadziałała grupa docker
wsl --shutdown
```

```
# [WSL]
command -v docker                           # /usr/bin/docker (nie ścieżka z Docker Desktop)
docker run --rm hello-world && docker compose version && docker buildx version
```

### Krok 3 — narzędzia CLI (mise)

Jeden menedżer wersji zamiast osobnego skryptu dla każdego narzędzia. Lista narzędzi jest w `.mise.toml` w repo.

```
# [WSL]
sudo apt-get install -y make jq dnsutils unzip
curl https://mise.run | sh
echo 'eval "$(~/.local/bin/mise activate bash)"' >> ~/.bashrc && exec bash
cd "$REPO_DIR" && mise trust && mise install   # python, node, uv, kubectl, helm, flux, k9s, cosign, gh, terraform, vault
uv tool install pre-commit && uv tool install ansible-core
mise ls --current && pre-commit --version && ansible --version | head -1
```

### Krok 4 — klucze SSH i Git

```
# [WSL] klucze i logowanie do GitHuba
ssh-keygen -t ed25519 -C "laptop-github" -f ~/.ssh/github_ed25519
ssh-keygen -t ed25519 -C "laptop-homelab" -f ~/.ssh/homelab_ed25519
gh auth login --hostname github.com --git-protocol ssh --web
gh auth refresh -h github.com -s admin:public_key,workflow
gh ssh-key add ~/.ssh/github_ed25519.pub --title "laptop-wsl"
git config --global user.name "Michał"
git config --global user.email "<email-z-GitHuba>"
git config --global init.defaultBranch main
git config --global pull.rebase true
```

```
# [WSL] ~/.ssh/config — StrictHostKeyChecking zostaje włączone (v1 je wyłączało, co otwiera drogę do MITM)
cat >> ~/.ssh/config <<'EOF'
Host github.com
  IdentityFile ~/.ssh/github_ed25519
Host nas nas.home.lan
  HostName 192.168.1.10
  User <uzytkownik-dsm>
  IdentityFile ~/.ssh/homelab_ed25519
Host k3s k3s.home.lan
  HostName 192.168.1.20
  User <uzytkownik-vm>
  IdentityFile ~/.ssh/homelab_ed25519
EOF
chmod 600 ~/.ssh/config
ssh -T git@github.com                       # "Hi <login>! You've successfully authenticated"
```

Klucz do NAS:
1. [przeglądarka] DSM → Panel sterowania → Terminal i SNMP → Włącz usługę SSH.
2. [przeglądarka] DSM → Panel sterowania → Użytkownik i grupa → Zaawansowane → Włącz usługę katalogu domowego użytkownika.
3. Skopiuj klucz:

```
# [WSL]
ssh-copy-id -i ~/.ssh/homelab_ed25519.pub nas
ssh nas 'chmod 755 ~ && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys'   # DSM jest wybredny co do uprawnień
ssh nas 'uname -a'                          # logowanie bez hasła
```

### Krok 5 — repozytorium na GitHubie

> Repo leży w `/mnt/c/git/dayplanner` (dysk Windows). Dostęp z WSL idzie przez 9P, więc `git status`, pytest i kontekst `docker build` są kilka razy wolniejsze niż na ext4, a obserwowanie zmian plików (inotify) bywa zawodne. Bez opcji `metadata` w `/etc/wsl.conf` bity uprawnień nie są zapisywane, dlatego w repo ustawiono `git config core.filemode false`. Zalecane ustawienie w `/etc/wsl.conf`: sekcja `[automount]` z `options = "metadata,umask=022,fmask=011"`, a potem `wsl --shutdown`.

```
# [WSL] 1) placeholder OWNER → Twój login (przed pierwszym commitem; docs/ pomijamy celowo)
cd "$REPO_DIR"
grep -rl OWNER --exclude-dir=.git --exclude-dir=docs . | xargs sed -i "s/OWNER/$GH_USER/g"
grep -rn OWNER --exclude-dir=.git --exclude-dir=docs . || echo "OK: OWNER zamieniony"

# [WSL] 2) środowisko Pythona i testy lokalnie
make venv && . .venv/bin/activate
make lint test

# [WSL] 3) hooki pre-commit (jeśli poprawią pliki, uruchom drugi raz)
pre-commit install --hook-type pre-commit --hook-type commit-msg
pre-commit run --all-files

# [WSL] 4) pierwszy commit i publiczne repo na GitHubie
git add . && git commit -m "chore: initial scaffold"
gh repo create dayplanner --public --source . --remote origin --push
gh repo edit --enable-squash-merge --enable-merge-commit=false --enable-rebase-merge=false --delete-branch-on-merge
gh repo view --web
```

### Weryfikacja fazy 0

- [ ] `docker run --rm hello-world` działa w WSL bez Docker Desktop
- [ ] `kubectl version --client`, `helm version`, `flux --version`, `cosign version` zwracają wersje
- [ ] `ssh -T git@github.com` potwierdza logowanie
- [ ] VS Code otwiera folder w kontekście WSL (pasek statusu: „WSL: Ubuntu-24.04”)
- [ ] `make test` przechodzi lokalnie

## Faza 1 — NAS: VM z K3s, Pi-hole (30 lis – 6 gru)

### Cel fazy

Jednowęzłowy K3s w VM na Synology, dostępny z WSL. DNS `home.lan` rozwiązywany w całej sieci.

### Krok 1 — adresy IP

Ustaw rezerwacje DHCP w routerze. W całym repo przyjęto: NAS `192.168.1.10`, VM K3s `192.168.1.20`, laptop `192.168.1.30`.

### Krok 2 — VM w Virtual Machine Manager

1. DSM → Centrum pakietów → Virtual Machine Manager (wymaga wolumenu Btrfs).
2. Utwórz VM: Ubuntu Server 24.04 LTS (ISO), 2 vCPU, 4 GB RAM, dysk 40 GB, sieć mostkowana (IP `192.168.1.20`).
3. Podczas instalacji włącz OpenSSH i dodaj klucz `homelab_ed25519.pub`.
4. Wyłącz swap w VM (`sudo swapoff -a` i usuń wpis z `/etc/fstab`).

### Krok 3 — instalacja K3s

Skrypt jest w `nas/k3s-vm/install-k3s.sh`. Uruchom go w VM. Instaluje K3s z kanału stable z wbudowanym Traefikiem (porty 80/443 na IP VM), szyfrowaniem Secretów i logiem audytu.

```
scp nas/k3s-vm/install-k3s.sh k3s.home.lan:
ssh k3s.home.lan 'bash install-k3s.sh'
```

### Krok 4 — kubeconfig w WSL

```
ssh k3s.home.lan 'sudo cat /etc/rancher/k3s/k3s.yaml' > ~/.kube/config
sed -i 's/127.0.0.1/k3s.home.lan/' ~/.kube/config && chmod 600 ~/.kube/config
kubectl get nodes -o wide
```

Osobny kubeconfig tylko do odczytu dla MCP:

```
kubectl apply -f nas/k3s-vm/mcp-readonly.yaml
bash nas/k3s-vm/make-mcp-kubeconfig.sh     # → ~/.kube/mcp-readonly.yaml
```

### Krok 5 — Pi-hole v6 (DNS home.lan)

Plik `nas/pihole/compose.yaml` → DSM Container Manager → Projekt (ścieżka `/volume1/docker/pihole`). Hasło ustaw w pliku `.env` obok (`PIHOLE_PASSWORD=...`, chmod 600). Wpisy DNS są zdefiniowane deklaratywnie w `FTLCONF_dns_hosts`, bez skryptu ani API (endpoint `/api/customdns` z v1 nie istnieje w Pi-hole v6).

| Nazwa | IP | Usługa |
|---|---|---|
| nas.home.lan, docs.home.lan | 192.168.1.10 | DSM, (Outline) |
| k3s.home.lan, vault.home.lan | 192.168.1.20 | API K3s, Vault (Traefik) |
| dayplanner-dev.home.lan, dayplanner.home.lan | 192.168.1.20 | aplikacja dev / prod (Traefik, port 80) |
| laptop.home.lan, grafana / prometheus / loki.home.lan | 192.168.1.30 | usługi na laptopie |

W routerze ustaw Pi-hole (`192.168.1.10`) jako DNS w DHCP. Tryb `dnsTunneling` w WSL przejmie DNS Windowsa, więc ręczna edycja `/etc/resolv.conf` nie jest potrzebna.

### Weryfikacja fazy 1

- [ ] `kubectl get nodes` z WSL pokazuje węzeł Ready
- [ ] `kubectl -n kube-system get pods` pokazuje traefik Running
- [ ] `nslookup dayplanner-dev.home.lan` zwraca 192.168.1.20 (z Windows i z WSL)
- [ ] `KUBECONFIG=~/.kube/mcp-readonly.yaml kubectl auth can-i delete pods -A` zwraca „no”

## Faza 2 — Aplikacja, CI, Flux i auto-deploy dev (7–13 gru)

### Cel fazy

Merge do `main` → GitHub Actions testuje i buduje obraz → Flux wykrywa nowy obraz i wdraża go na `dev`, a aplikacja zwraca SHA commita.

### Struktura repozytorium

```
dayplanner/
├── app/                      # Flask + testy (pytest)
├── Dockerfile                # multi-stage, UID 10001, ARG COMMIT_SHA
├── k8s/
│   ├── base/                 # Deployment, Service, Ingress (Traefik), NetworkPolicy
│   ├── overlays/dev|prod/    # namespace, host, repliki, tag obrazu (aktualizuje Flux)
│   └── policies/             # Kyverno (Faza 5)
├── clusters/nas/             # co Flux wdraża w klastrze
├── .github/workflows/        # ci.yaml, release.yaml
├── laptop/                   # compose z usługami laptopa
├── nas/                      # K3s VM, Pi-hole
├── tools/mcp/                # mcp-run, instalator, konfiguracje Claude
└── docs/ROADMAP.md
```

### Krok 1 — aplikacja i obraz

- Zależności runtime są w `app/requirements.txt` (flask, gunicorn), a deweloperskie w `requirements-dev.txt` (pytest, ruff), więc pytest nie trafia do obrazu.
- Dockerfile deklaruje `ARG COMMIT_SHA` → `ENV COMMIT_SHA`, a CI przekazuje wartość przez `build-args`. W v1 brakowało ARG, więc aplikacja zawsze zwracała `unknown`.
- Użytkownik ma numeryczny UID 10001, więc kubelet może zweryfikować `runAsNonRoot`.
- Lokalnie: `make run` → http://localhost:8080.

### Krok 2 — CI (`.github/workflows/ci.yaml`)

| Zdarzenie | Job `test` | Job `build` |
|---|---|---|
| pull_request | ruff, pytest + coverage, SonarQube Cloud | build bez push, skan Grype |
| push na main | jak wyżej | push do GHCR (`main-<run>-<sha7>`, `sha-<sha>`), Grype → Security, SBOM, cosign keyless |

Najważniejsze poprawki względem v1:
- tag obrazu nadaje `docker/metadata-action` (składnia `github.sha::7` z v1 nie istnieje w GitHub Actions);
- skan i podpis używają digestu z wyjścia `steps.build.outputs.digest` (krok build ma `id: build`);
- wszystkie joby działają na `ubuntu-latest`.

Po pierwszym pushu ustaw widoczność pakietu w GitHub → Packages → dayplanner → Package settings na Public, żeby K3s pobierał obraz bez imagePullSecret.

### Krok 3 — reguły gałęzi main (Settings → Rules → Rulesets)

- Require a pull request before merging; wymagane zatwierdzenia: 0 (przy pracy solo nie możesz zatwierdzić własnego PR-a, więc wymaganie 1 zatwierdzenia z v1 zablokowałoby każdy merge).
- Require status checks: `test`, `build`.
- Block force pushes, Restrict deletions, Require linear history.
- Bypass list: Deploy keys (tylko Flux commituje tagi obrazów bezpośrednio na main).

### Krok 4 — bootstrap Flux

Utwórz fine-grained PAT (Administration R/W i Contents R/W dla repo dayplanner). Jest potrzebny tylko na czas bootstrapu, bo Flux dalej używa deploy key.

```
export GITHUB_TOKEN=<PAT>
flux bootstrap github \
  --owner=<login> --repository=dayplanner --personal \
  --branch=main --path=clusters/nas \
  --read-write-key \
  --components-extra=image-reflector-controller,image-automation-controller
```

Flux tworzy `clusters/nas/flux-system/` i zaczyna stosować `clusters/nas/kustomization.yaml`: namespaces, `dayplanner-dev` i image automation.

### Krok 5 — jak działa deploy na dev

1. CI publikuje obraz `main-42-a1b2c3d`.
2. `ImagePolicy dayplanner-dev` wybiera najwyższy numer runu.
3. `ImageUpdateAutomation` commituje nowy tag do `k8s/overlays/dev/kustomization.yaml` (znacznik `$imagepolicy`) z dopiskiem `[skip ci]`.
4. Kustomization `dayplanner-dev` stosuje zmianę i czeka na Ready (`wait: true`). Nieudany rollout oznacza stan NotReady, a stare pody dalej obsługują ruch (`maxUnavailable: 0`).

```
flux get images all
flux get kustomizations --watch
curl http://dayplanner-dev.home.lan/
```

### Weryfikacja fazy 2

- [ ] PR uruchamia `test` i `build` (bez push), a wyniki Grype są widoczne w PR
- [ ] Merge do main publikuje obraz w GHCR z tagami `main-<run>-<sha7>` i `sha-<sha>`
- [ ] W historii repo pojawia się commit `chore(deploy): update images [skip ci]` od fluxcdbot
- [ ] `curl http://dayplanner-dev.home.lan/` zwraca JSON z pełnym SHA commita i `"environment": "dev"`

## Faza 3 — Bezpieczeństwo: Vault, ESO, skanowanie, podpisy (14–22 gru)

### Cel fazy

Żaden sekret nie leży w repo ani w zmiennych CI. Obrazy są skanowane, mają SBOM i podpis weryfikowalny w klastrze.

### Krok 1 — Vault (standalone, dane na PVC)

```
helm repo add hashicorp https://helm.releases.hashicorp.com
helm install vault hashicorp/vault -n security --create-namespace \
  --set injector.enabled=false \
  --set server.dataStorage.size=1Gi \
  --set server.resources.requests.memory=128Mi \
  --set server.resources.limits.memory=256Mi \
  --set server.ingress.enabled=true \
  --set server.ingress.ingressClassName=traefik \
  --set 'server.ingress.hosts[0].host=vault.home.lan'

kubectl -n security exec vault-0 -- vault operator init -key-shares=1 -key-threshold=1 -format=json > ~/vault-init.json
# Klucz unseal i root token przenieś do menedżera haseł i usuń plik.
kubectl -n security exec vault-0 -- vault operator unseal <UNSEAL_KEY>
```

Po restarcie poda Vault jest zapieczętowany, więc trzeba ponowić `unseal`. To świadomy kompromis w homelabie. Auto-unseal wymaga KMS.

### Krok 2 — sekrety i polityki

```
export VAULT_ADDR=http://vault.home.lan VAULT_TOKEN=<root>
vault secrets enable -path=kv kv-v2
vault kv put kv/dayplanner/dev groq_api_key=<klucz-dev>
vault kv put kv/dayplanner/prod groq_api_key=<klucz-prod>

vault policy write eso-dayplanner - <<'EOF'
path "kv/data/dayplanner/*" { capabilities = ["read"] }
EOF
vault policy write mcp-readonly - <<'EOF'
path "kv/metadata/*" { capabilities = ["list"] }
EOF

vault auth enable kubernetes
vault write auth/kubernetes/config kubernetes_host=https://kubernetes.default.svc
vault write auth/kubernetes/role/eso \
  bound_service_account_names=external-secrets \
  bound_service_account_namespaces=external-secrets \
  policies=eso-dayplanner ttl=1h

vault token create -policy=mcp-readonly -period=720h -display-name=mcp   # → ~/.config/mcp/env
```

Polityka `mcp-readonly` pozwala Claude'owi listować ścieżki bez odczytu wartości. Root token unieważnij po konfiguracji (`vault token revoke`), a do administracji używaj osobnego tokenu admina.

### Krok 3 — External Secrets Operator (Kubernetes auth, bez statycznego tokenu)

```
helm repo add external-secrets https://charts.external-secrets.io
helm install external-secrets external-secrets/external-secrets -n external-secrets --create-namespace
```

```
apiVersion: external-secrets.io/v1
kind: ClusterSecretStore
metadata:
  name: vault
spec:
  provider:
    vault:
      server: http://vault.security.svc.cluster.local:8200
      path: kv
      version: v2
      auth:
        kubernetes:
          mountPath: kubernetes
          role: eso
          serviceAccountRef:
            name: external-secrets
            namespace: external-secrets
---
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: dayplanner
  namespace: dev
spec:
  refreshInterval: 15m
  secretStoreRef:
    kind: ClusterSecretStore
    name: vault
  target:
    name: dayplanner-secrets
  data:
    - secretKey: GROQ_API_KEY
      remoteRef:
        key: dayplanner/dev      # względem path: kv (w v1 prefiks się dublował)
        property: groq_api_key
```

Pliki ExternalSecret dodaj do `k8s/overlays/dev` i `k8s/overlays/prod`, a w Deployment dopisz `envFrom: secretRef: dayplanner-secrets`.

### Krok 4 — skanowanie CVE

CI używa Grype (mniej RAM, oficjalna akcja `anchore/scan-action`). Build kończy się błędem przy podatnościach HIGH/CRITICAL, a wyniki trafiają do Security → Code scanning. Lokalnie przed pushem uruchom `make scan` (Trivy w kontenerze, bez instalacji).

### Krok 5 — SBOM i podpis keyless

Job `build` na main generuje SBOM SPDX (`anchore/sbom-action`), podpisuje obraz (`cosign sign`) i dołącza SBOM jako atestację (`cosign attest`). Tożsamość pochodzi z tokenu OIDC GitHub Actions (`permissions: id-token: write`), więc nie ma kluczy do przechowywania. Ręczna weryfikacja:

```
cosign verify ghcr.io/<login>/dayplanner:main-42-a1b2c3d \
  --certificate-identity=https://github.com/<login>/dayplanner/.github/workflows/ci.yaml@refs/heads/main \
  --certificate-oidc-issuer=https://token.actions.githubusercontent.com
```

W klastrze podpis weryfikuje Kyverno (`k8s/policies/verify-image-signature.yaml`, Faza 5).

### Krok 6 — gdzie są sekrety

| Sekret | Miejsce | Używa |
|---|---|---|
| GITHUB_TOKEN | automatyczny | CI: push do GHCR |
| SONAR_TOKEN | GitHub Secrets | CI: SonarQube Cloud |
| Podpis obrazów | brak klucza (keyless OIDC) | CI: cosign |
| Sekrety aplikacji | Vault `kv/dayplanner/*` | aplikacja przez ESO |
| Deploy key Flux | GitHub (deploy key) + Secret w `flux-system` | Flux |
| Tokeny MCP | `~/.config/mcp/env` (chmod 600) | mcp-run |

### Weryfikacja fazy 3

- [ ] Po restarcie poda `vault-0` i `unseal` sekrety są na miejscu
- [ ] `kubectl -n dev get secret dayplanner-secrets` istnieje, a ExternalSecret ma status SecretSynced
- [ ] Obraz z celową podatnością (np. stara wersja bazowa) blokuje build
- [ ] `cosign verify` przechodzi, a SBOM jest widoczny jako atestacja (`cosign download attestation`)
- [ ] Token MCP: `vault kv list kv/dayplanner` działa, a `vault kv get kv/dayplanner/dev` zwraca błąd uprawnień

## Faza 4 — Prod: release przez tag, rollback, NetworkPolicy (23 gru – 3 sty)

### Model środowisk

| Środowisko | Źródło | Wyzwalacz | Akceptacja |
|---|---|---|---|
| dev | obraz `main-<run>-<sha7>` | każdy merge do main (Flux) | brak |
| prod | obraz `vX.Y.Z` (ten sam digest co na dev) | git tag vX.Y.Z | Environment `prod`: Required reviewers |

### Krok 1 — Environment prod

GitHub → Settings → Environments → `prod`: Required reviewers (Ty), Deployment tags: `v*`. Możesz zatwierdzać własne wdrożenia, jeśli opcja „Prevent self-review” jest wyłączona.

### Krok 2 — włącz prod w Flux

W `clusters/nas/kustomization.yaml` odkomentuj `dayplanner-prod.yaml`, a potem commit przez PR.

### Krok 3 — wydanie

```
git checkout main && git pull
git tag -a v0.1.0 -m "v0.1.0" && git push origin v0.1.0
```

Workflow `release.yaml` czeka na zatwierdzenie, a potem nadaje istniejącemu obrazowi `sha-<commit>` tag `v0.1.0`. Sprawdza przy tym, że digest się nie zmienił, więc podpis pozostaje ważny. Na koniec tworzy GitHub Release z notatkami. `ImagePolicy dayplanner-prod` (semver) wykrywa tag, Flux commituje go do `k8s/overlays/prod` i wdraża.

### Krok 4 — rollback

- Nieudany rollout: nowe pody nie przechodzą readiness, stare dalej obsługują ruch (`maxUnavailable: 0`), a Kustomization ma stan NotReady.
- Szybki rollback ręczny działa, ale Flux go cofnie przy następnej rekoncyliacji:
  - `flux suspend kustomization dayplanner-prod` zatrzymuje Flux;
  - `kubectl -n prod rollout undo deployment/dayplanner` przywraca poprzednią wersję.
- Rollback w modelu GitOps (docelowy):
  1. `flux suspend image update dayplanner` wstrzymuje automatyczne aktualizacje tagów.
  2. Ustaw poprzedni tag w `k8s/overlays/prod/kustomization.yaml` i scal przez PR.
  3. Napraw błąd i wydaj `v0.1.2`, a potem `flux resume image update dayplanner`.

### Krok 5 — NetworkPolicy

Plik `k8s/base/networkpolicy.yaml` jest wspólny dla dev i prod:
- domyślnie blokuje cały ruch przychodzący i wychodzący (`default-deny`);
- wpuszcza ruch tylko z Traefika (kube-system) na port 8080;
- pozwala wychodzić do DNS klastra i na HTTPS do internetu (np. Groq API), ale bez dostępu do sieci 192.168.0.0/16 i pozostałych prywatnych zakresów.

K3s egzekwuje NetworkPolicy (wbudowany kube-router).

### Weryfikacja fazy 4

- [ ] Tag `v0.1.0` czeka na zatwierdzenie w zakładce Actions
- [ ] Po zatwierdzeniu `curl http://dayplanner.home.lan/` zwraca `"environment": "prod"`, a `kubectl -n prod get pods` pokazuje 2 repliki
- [ ] Digest obrazu na prod jest identyczny jak na dev (`kubectl get pod -o jsonpath='{..imageID}'`)
- [ ] Zły endpoint w probe: rollout nie przechodzi, stara wersja dalej odpowiada
- [ ] `kubectl -n dev run t --rm -it --image=busybox:1.36 -- wget -qO- http://dayplanner.prod` kończy się timeoutem

## Faza 5 — SonarQube Cloud i Kyverno (4–9 sty)

### Krok 1 — SonarQube Cloud

1. sonarcloud.io → zaloguj przez GitHub → zaimportuj organizację i repo dayplanner.
2. Administration → Analysis Method: wyłącz Automatic Analysis (analiza idzie z CI, z pokryciem testami).
3. Dodaj sekret `SONAR_TOKEN` w GitHub i uzupełnij `sonar-project.properties` (organization, projectKey).
4. Quality gate „Sonar way”: pokrycie nowego kodu ≥ 80%, duplikacje ≤ 3%, ocena A, brak nowych krytycznych problemów.

Job `test` uruchamia skan z `sonar.qualitygate.wait=true`, więc niezaliczony gate blokuje merge.

Lokalnie (opcjonalnie): `docker compose --profile sonar up -d` w `laptop/` daje SonarQube na http://localhost:9000, który możesz połączyć z rozszerzeniem SonarQube for IDE w trybie connected mode.

### Krok 2 — Kyverno z oszczędnymi ustawieniami

```
helm repo add kyverno https://kyverno.github.io/kyverno/
helm install kyverno kyverno/kyverno -n kyverno --create-namespace \
  --set admissionController.replicas=1 \
  --set backgroundController.replicas=1 \
  --set cleanupController.enabled=false \
  --set reportsController.resources.limits.memory=128Mi
```

Polityki w `k8s/policies/` (włącz `policies.yaml` w `clusters/nas/kustomization.yaml`):

| Polityka | Co wymusza |
|---|---|
| require-run-as-non-root | `runAsNonRoot: true` (pod lub każdy kontener) |
| require-resource-limits | `limits.cpu` i `limits.memory` |
| disallow-latest-tag | jawny tag lub digest, zakaz `:latest` |
| verify-dayplanner-signature | podpis cosign z workflow `ci.yaml@refs/heads/main`, podmiana tagu na digest |

Deployment aplikacji spełnia wszystkie polityki. W v1 `require-run-as-non-root` blokowała własną aplikację.

### Weryfikacja fazy 5

- [ ] Obniżenie pokrycia poniżej 80% w PR: quality gate Failed, merge zablokowany
- [ ] `kubectl -n dev run t --image=nginx:latest` jest odrzucony (latest, root, brak limitów)
- [ ] Niepodpisany obraz (zbudowany i wypchnięty do GHCR ręcznie z laptopa, z pominięciem CI) jest odrzucony
- [ ] Pody dayplanner w dev/prod działają po włączeniu polityk

## Faza 6 — Terraform i Ansible (10–15 sty)

### Podział odpowiedzialności

| Warstwa | Narzędzie | Zakres |
|---|---|---|
| System VM, K3s | Ansible | pakiety, unattended-upgrades, instalacja K3s, pobranie kubeconfig |
| Konfiguracja GitHub i Vault | Terraform | repo, rulesety, environments, secrets; polityki i auth w Vault |
| Zasoby w klastrze | Flux (GitOps) | aplikacja, polityki, a docelowo HelmRelease dla Vault/ESO/Kyverno |

Terraform nie zarządza zasobami Kubernetes, którymi zarządza Flux. Dwa narzędzia dla tych samych zasobów oznaczają ciągły dryf.

### Krok 1 — Terraform

```
terraform/
├── providers.tf      # integrations/github, hashicorp/vault
├── github.tf         # github_repository, github_repository_ruleset, github_repository_environment, github_actions_secret
├── vault.tf          # vault_mount, vault_policy, vault_kubernetes_auth_backend_role
├── variables.tf
└── outputs.tf
```

Stan: backend lokalny z kopią w Hyper Backup na start. Terraform uruchamiasz z laptopa, bo GitHub-hosted runner nie dosięgnie Vault w LAN. CI robi tylko `terraform fmt -check`, `terraform validate` i tflint.

Import istniejących zasobów zamiast tworzenia od zera: `terraform import github_repository.dayplanner dayplanner`.

### Krok 2 — Ansible

```
ansible/
├── inventory.yml           # k3s.home.lan, ansible_user, klucz homelab_ed25519
├── playbooks/site.yml      # common + k3s
└── roles/
    ├── common/             # apt upgrade, unattended-upgrades, swapoff, chrony
    └── k3s/                # instalacja (jak nas/k3s-vm/install-k3s.sh), creates: /usr/local/bin/k3s
```

```
ansible -i ansible/inventory.yml all -m ping
ansible-playbook -i ansible/inventory.yml ansible/playbooks/site.yml --check --diff
```

Ansible celuje w VM z Ubuntu, nie w DSM (DSM nie ma standardowego Pythona ani menedżera pakietów).

### Weryfikacja fazy 6

- [ ] `terraform plan` po imporcie nie pokazuje zmian
- [ ] Zmiana rulesetu przez Terraform jest widoczna w GitHub Settings
- [ ] Drugi przebieg playbooka: `changed=0` (idempotencja)
- [ ] Nowa VM od zera: Ansible + `flux bootstrap` odtwarzają środowisko

## Strategia gałęzi i checklisty

### Trunk-based

| Gałąź | Cel | CI | CD |
|---|---|---|---|
| main | zawsze wdrażalny kod | push: build + publikacja | auto dev (Flux) |
| feature/*, fix/* | krótkie zmiany (≤ 2 dni) | PR: test + build bez push | brak |
| tag vX.Y.Z | wydanie | release.yaml (zatwierdzenie) | prod (Flux) |

Przepływ pracy:
1. `git switch -c feature/x`
2. Commity (Conventional Commits), `git push -u origin feature/x`, `gh pr create`
3. CI zielone → squash merge
4. Flux wdraża na dev
5. Gdy dev jest stabilny: `git tag vX.Y.Z` → zatwierdzenie → prod

### Checklista przed merge do main

- [ ] CI zielone: ruff, pytest, quality gate, Grype bez HIGH/CRITICAL
- [ ] Hooki pre-commit przeszły (gitleaks, detect-private-key, conventional commit)
- [ ] Opis PR: co zmieniono i jak przetestowano
- [ ] Zmiany w k8s sprawdzone przez `make k8s-render`

### Checklista przed wydaniem (tag)

- [ ] Dev stabilny od ≥ 24 h (Grafana: brak restartów i błędów 5xx)
- [ ] Obraz podpisany (`cosign verify`)
- [ ] Znany poprzedni tag do rollbacku
- [ ] Notatki wydania wygenerowane przez `gh release` (z Conventional Commits)

### Conventional Commits

```
feat: add AI day plan endpoint
fix: correct environment variable name
ci: add SBOM attestation
chore(deps): update flask to 3.1.3
```

## Elementy dodatkowe

### Observability: Alloy na NAS → stos na laptopie

Na laptopie uruchom `cd laptop && docker compose --profile obs up -d`. W K3s zainstaluj chart `grafana/k8s-monitoring` (Alloy + kube-state-metrics + logi podów) z celami na laptopie. Przykładowe values:

```
cluster:
  name: nas-k3s
destinations:
  - name: prometheus
    type: prometheus
    url: http://laptop.home.lan:9090/api/v1/write
  - name: loki
    type: loki
    url: http://laptop.home.lan:3100/loki/api/v1/push
clusterMetrics:
  enabled: true
podLogs:
  enabled: true
```

Struktura values zależy od wersji chartu, więc sprawdź ją dla wersji, którą instalujesz.

### Pozostałe

- Renovate: zainstaluj aplikację GitHub; konfiguracja jest w `renovate.json` (pinowanie akcji do digestów, automerge minor/patch dla Pythona).
- Powiadomienia Flux: Provider `github` + Alert publikują status wdrożenia jako status commita w GitHub.
- Backup: snapshot VM w Virtual Machine Manager, Hyper Backup katalogów `/volume1/docker`, `vault operator raft snapshot` niepotrzebny przy storage file (wystarczy snapshot VM).
- cert-manager: TLS w LAN z własnym CA (ClusterIssuer typu CA); przy własnej domenie Let's Encrypt DNS-01.
- Reusable workflows: wydziel build/scan do `workflow_call`, gdy pojawi się drugi serwis.
- DORA: deployment frequency i lead time da się liczyć z historii commitów fluxcdbot i tagów.
- Dokumentacja: docs-as-code (Markdown w repo, MkDocs Material publikowany na GitHub Pages przez Actions) zamiast Outline. Zero RAM na NAS, wersjonowanie razem z kodem, a Claude czyta pliki bezpośrednio. Outline zostaje opcją, jeśli zależy Ci na edytorze wiki.

## VS Code / Claude MCP

### Co było nie tak w v1

- `@kubernetes-mcp-server/mcp-server`, `@modelcontextprotocol/server-git`, `@outline/mcp-server`, `@tychota/mcp-server-vault` i `@punkpeye/mcp-prometheus` nie istnieją w npm.
- `@modelcontextprotocol/server-github` i `server-postgres` są archiwalne i bez wsparcia.
- Endpointy `vault.home.lan:8200/v1/mcp` i `sonar…/api/mcp` nie istnieją.
- Blok `env` w `claude_desktop_config.json` nie przechodzi do WSL (`wsl.exe` przekazuje tylko zmienne z `WSLENV`), a `wsl -- npx` nie widzi node z nvm.
- Tokeny i hasło do Postgresa leżały jawnie w JSON-ie.

### Rozwiązanie: wrapper `mcp-run`

Claude Desktop, Claude Code i VS Code uruchamiają ten sam skrypt `~/.local/bin/mcp-run <serwer>`. Skrypt:
- ładuje PATH (mise/nvm) i sekrety z `~/.config/mcp/env` (chmod 600);
- uruchamia właściwy serwer w przypiętej wersji.

```
bash tools/mcp/install.sh          # binarki github-mcp-server i vault-mcp-server, mcp-run, szablon env
nano ~/.config/mcp/env             # tokeny
```

| Serwer | Pakiet (zweryfikowany 25.11.2026) | Uprawnienia |
|---|---|---|
| kubernetes | npm `kubernetes-mcp-server` z `--read-only` | kubeconfig SA z rolą `view` |
| github | `github/github-mcp-server` (oficjalny, binarka) | fine-grained PAT, tylko repo dayplanner |
| filesystem | npm `@modelcontextprotocol/server-filesystem` | `/mnt/c/git` |
| git | PyPI `mcp-server-git` (uvx) | repo dayplanner |
| vault | `hashicorp/vault-mcp-server` (oficjalny) | token z polityką `mcp-readonly` (tylko list) |
| sonarqube | Docker `sonarsource/sonarqube-mcp` (oficjalny) | token SonarQube Cloud |
| prometheus | PyPI `prometheus-mcp-server` (uvx) | Prometheus na laptopie |
| outline (opcja) | PyPI `mcp-outline` (uvx) | token API Outline |

Postgres MCP usunięto: odpytywanie wewnętrznej bazy Outline to antywzorzec, a aplikacja nie ma jeszcze bazy. Gdy ją dostanie, użyj `postgres-mcp --access-mode=restricted` z użytkownikiem tylko do odczytu.

Pliki konfiguracyjne w repo:
- `tools/mcp/claude_desktop_config.json` → skopiuj do `%APPDATA%\Claude\claude_desktop_config.json`
- `.mcp.json` → Claude Code (w WSL) ładuje go automatycznie z katalogu repo
- `.vscode/mcp.json` → VS Code

### Weryfikacja

- [ ] Każdy serwer startuje ręcznie: `mcp-run kubernetes` czeka na stdin bez błędów na stderr
- [ ] Claude Desktop → ikona narzędzi pokazuje 7 serwerów
- [ ] „Pokaż pody w namespace dev” działa, a „usuń pod” jest odrzucone (read-only)
- [ ] Vault MCP listuje ścieżki, ale nie zwraca wartości

## AI w aplikacji

| Opcja | Gdzie działa | Uwagi |
|---|---|---|
| Groq API (Llama) | chmura | darmowy tier z limitami, bardzo niska latencja: dobry start |
| Gemini API | chmura | darmowy tier |
| Claude API (Haiku 5.5, `claude-haiku-5-5`) | chmura | najtańszy model Claude; sprawdź aktualny cennik |
| Ollama | laptop (profil `ai`) | do eksperymentów offline; na NAS za wolna |

Ceny i limity darmowych tierów zmieniają się często, więc sprawdź je u dostawcy przed wyborem. Klucz API trafia do Vault (`kv/dayplanner/<env>`) i przez ESO do Secret `dayplanner-secrets`, nigdy do kodu. NetworkPolicy dopuszcza z poda tylko ruch HTTPS na zewnątrz.

## Gotowy prompt do kolejnych sesji z AI

KONTEKST PROJEKTU: Jestem Cloud/DevOps Engineerem z 20+ latami doświadczenia (GCP, K8s, Terraform, Datadog). Uczę się GitHub Actions i GitOps przez budowę realnego projektu.

Środowisko: Windows 11 + WSL2 (Ubuntu 24.04, Docker Engine, mise) + VS Code; Synology DS920+ (8 GB) z VM Ubuntu i K3s; laptop 16 GB uruchamia observability i narzędzia na żądanie.

Stack:
- Repo/CI: GitHub (publiczne), GitHub Actions na hosted runners, GHCR
- GitOps: Flux CD (image automation), Kustomize overlays dev/prod, trunk-based, release przez tag vX.Y.Z
- Sekrety: HashiCorp Vault + External Secrets Operator (Kubernetes auth)
- Bezpieczeństwo: Grype, SBOM SPDX, cosign keyless, Kyverno
- Jakość: ruff, pytest, SonarQube Cloud
- IaC: Terraform (GitHub, Vault), Ansible (VM, K3s)
- Monitoring: Grafana Alloy (NAS) → Prometheus/Loki/Grafana (laptop)
- AI w aplikacji: Groq API

Faza projektu: [WSTAW, np. Faza 3 — Vault + ESO]
Aktualne zadanie: [OPISZ]
Co już zrobiłem: [OPISZ]
Problem/pytanie: [PYTANIE LUB BŁĄD]

Preferowana forma odpowiedzi: konkretne kroki z kodem gotowym do wykonania, ze wskazaniem pułapek na DS920+/WSL i alternatywą, jeśli krok może się nie udać.
