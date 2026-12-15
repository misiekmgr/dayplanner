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
  ( [ -d dayplanner.git ] || git clone --mirror https://github.com/<login>/dayplanner.git ) && \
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

## Jak korzystać z komend

Pierwsza linia każdego bloku mówi, gdzie go uruchomić:

| Znacznik | Gdzie |
|---|---|
| `# [WSL]` | terminal Ubuntu-24.04 na laptopie (np. terminal VS Code), w katalogu repo |
| `# [PowerShell admin]` | PowerShell w Windows uruchomiony jako administrator |
| `# [VM k3s]` | VM z K3s (`ssh k3s`) |
| `# [NAS]` | Synology DSM (`ssh nas`) |
| `[przeglądarka]` | kroki, których nie da się wykonać z CLI |

Wartości w `<nawiasach>` uzupełniasz sam. Pozostałe komendy korzystają ze zmiennych, które ustawiasz raz:

```
# [WSL]
cat >> ~/.bashrc <<'EOF'
# --- dayplanner homelab ---
export GH_USER=misiekmgr
export REPO_DIR=$HOME/projects/dayplanner
export NAS_IP=192.168.10.220 K3S_IP=192.168.10.20 LAPTOP_IP=192.168.10.246
export WIN_HOME=/mnt/c/Users/User
EOF
source ~/.bashrc && cd "$REPO_DIR"
```

## Faza 0 — Laptop: WSL2, Docker, narzędzia (23–29 lis)

### Cel fazy

VS Code pracuje w WSL2, Docker Engine działa natywnie w WSL, wszystkie CLI są zainstalowane, a repo istnieje na GitHubie.

### Krok 1 — limity WSL2

Plik `laptop/wslconfig.example` ustawia 10 GB RAM i 6 vCPU dla WSL oraz automatyczne zwalnianie pamięci.

> Laptop ma Windows 10 22H2. WSL działa tam w trybie NAT: dostaje adres z sieci 172.x, który zmienia się po każdym restarcie WSL, i nie jest widoczny z LAN. Tryb `networkingMode=mirrored`, `dnsTunneling` i firewall Hyper-V (`New-NetFirewallHyperVRule`) są dostępne dopiero od Windows 11 22H2. Alloy na NAS musi jednak wysyłać dane do Prometheusa i Lokiego w WSL, więc skrypt `laptop/wsl-portproxy.ps1` przekierowuje porty 9090/3100/3000 z IP laptopa (192.168.10.246) do WSL (`netsh interface portproxy`) i dodaje regułę firewalla ograniczoną do sieci 192.168.10.0/24. Po aktualizacji do Windows 11 wystarczy tryb mirrored, a skrypt można usunąć.

```
# [WSL] kopia obecnej konfiguracji i nowa wersja z repo
cp "$WIN_HOME/.wslconfig" "$WIN_HOME/.wslconfig.bak" 2>/dev/null || true
cp laptop/wslconfig.example "$WIN_HOME/.wslconfig"

# [WSL] skrypt przekierowania portów na dysk Windows (zadanie harmonogramu uruchamia go stamtąd)
mkdir -p "$WIN_HOME/scripts" && cp laptop/wsl-portproxy.ps1 "$WIN_HOME/scripts/"
```

```
# [PowerShell admin] restart WSL z nową konfiguracją
wsl --shutdown

# [PowerShell admin] sieć domowa jako Private (reguła firewalla działa tylko w tym profilu)
Get-NetConnectionProfile | Format-Table Name, InterfaceAlias, NetworkCategory
Set-NetConnectionProfile -InterfaceAlias "<Wi-Fi lub Ethernet>" -NetworkCategory Private

# [PowerShell admin] pierwsze uruchomienie: przekierowanie portów + reguła firewalla
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\scripts\wsl-portproxy.ps1"

# [PowerShell admin] uruchamianie przy każdym logowaniu (IP WSL zmienia się po restarcie)
$action  = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$env:USERPROFILE\scripts\wsl-portproxy.ps1`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$trigger.Delay = "PT1M"
Register-ScheduledTask -TaskName "WSL portproxy" -Action $action -Trigger $trigger -RunLevel Highest -Force
```

Po każdym ręcznym `wsl --shutdown` uruchom skrypt jeszcze raz (albo `Start-ScheduledTask "WSL portproxy"`).

```
# [WSL] po ponownym otwarciu terminala
free -g | head -2                          # total ≈ 9–10
hostname -I | cut -d' ' -f1                # IP WSL (172.x) — na to wskazuje portproxy
```

```
# [PowerShell admin] stan przekierowania
netsh interface portproxy show v4tov4      # 192.168.10.246:9090 -> <IP WSL>:9090 itd.
Get-NetFirewallRule -DisplayName "WSL observability (LAN)" | Format-Table DisplayName, Enabled, Profile
```

Pełny test z NAS jest w sekcji Observability, gdy usługi już działają.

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

> Jeśli po instalacji `flux`, `gh` albo `uv` daje „command not found”, sprawdź `mise ls`. Status `missing` oznacza, że dla tego katalogu nie wykonano `mise install`, a `mise trust --show` z wynikiem `untrusted` znaczy, że mise ignoruje `.mise.toml`. Zaufanie jest przypisane do ścieżki, więc po przeniesieniu lub sklonowaniu repo uruchom ponownie `mise trust && mise install`, a potem `exec bash`. Narzędzia zainstalowane wcześniej innymi metodami (`/usr/local/bin/kubectl`, `helm`, `cosign`, `terraform`/`vault` z apt) nie przeszkadzają, bo mise ma pierwszeństwo w PATH.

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
  HostName 192.168.10.220
  User <uzytkownik-dsm>
  IdentityFile ~/.ssh/homelab_ed25519
Host k3s k3s.home.lan
  HostName 192.168.10.20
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

> Repo leży w systemie plików Linuksa (`~/projects/dayplanner`, ext4), a nie na dysku Windows (`/mnt/c`). Na `/mnt/c` git, pytest, pre-commit i `docker build` działają kilka razy wolniej, bity wykonywalności nie trafiają do gita, a obserwowanie zmian plików bywa zawodne. VS Code otwiera repo przez rozszerzenie WSL (`code ~/projects/dayplanner`), a Eksplorator Windows widzi je pod `\\wsl.localhost\Ubuntu-24.04\home\michal\projects\dayplanner`.

```
# [WSL] 1) placeholder OWNER → Twój login (przed pierwszym commitem; docs/ pomijamy celowo)
cd "$REPO_DIR"
grep -rl OWNER --exclude-dir=.git --exclude-dir=docs . | xargs sed -i "s/OWNER/$GH_USER/g"
grep -rn OWNER --exclude-dir=.git --exclude-dir=docs . || echo "OK: OWNER zamieniony"

# [WSL] 2) testy lokalnie (make sam tworzy .venv przy pierwszym uruchomieniu, aktywacja niepotrzebna)
make lint test

# [WSL] 3) hooki pre-commit (jeśli poprawią pliki, uruchom drugi raz)
pre-commit install --hook-type pre-commit --hook-type commit-msg
pre-commit run --all-files

# [WSL] 4) commit: usuń z indeksu pliki, które ignoruje .gitignore (np. __pycache__), dodaj resztę
git rm -r --cached --ignore-unmatch -q app/__pycache__ app/tests/__pycache__
git add . && git status --short && git commit -m "chore: initial scaffold"

# [WSL] 5) publiczne repo na GitHubie (tworzone tylko, jeśli jeszcze nie istnieje) i push
gh auth setup-git
gh repo view "$GH_USER/dayplanner" >/dev/null 2>&1 || gh repo create "$GH_USER/dayplanner" --public
git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$GH_USER/dayplanner.git"
git push -u origin main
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

Ustaw rezerwacje DHCP w routerze. W całym repo przyjęto: NAS `192.168.10.220`, VM K3s `192.168.10.20`, laptop `192.168.10.246`.

### Krok 2 — Pi-hole v6 (DNS home.lan)

Pi-hole idzie pierwszy, bo kolejne kroki używają nazw `*.home.lan`. Wpisy DNS są zdefiniowane deklaratywnie w `FTLCONF_dns_hosts` w `nas/pihole/compose.yaml`, bez skryptu ani API (endpoint `/api/customdns` z v1 nie istnieje w Pi-hole v6).

1. [przeglądarka] DSM → Centrum pakietów → zainstaluj Container Manager (tworzy udział `docker`).
2. [przeglądarka] DSM → Panel sterowania → Terminal i SNMP → **Włącz usługę SSH** (port 22). Panel sterowania → Użytkownik i grupa → Zaawansowane → **Włącz usługę katalogu domowego użytkownika**. Konto musi należeć do grupy `administrators`.
3. Logowanie kluczem. DSM nadaje katalogom domowym ACL `drwxrwxrwx+`, a sshd odrzuca klucze z katalogu, do którego może pisać każdy:

```
# [WSL] wpisz login DSM w ~/.ssh/config (Host nas), potem wgraj klucz (pyta o hasło DSM)
sed -i 's/<uzytkownik-dsm>/TWOJ_LOGIN/' ~/.ssh/config
cat ~/.ssh/homelab_ed25519.pub | ssh -o PubkeyAuthentication=no nas \
  'mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 755 ~ && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys && ls -ld ~ ~/.ssh ~/.ssh/authorized_keys'
# jeśli ~ dalej ma "+" (ACL), usuń ACL z katalogu domowego:
ssh -t -o PubkeyAuthentication=no nas 'sudo synoacltool -del ~ ; chmod 755 ~ ; ls -ld ~'
ssh nas whoami     # bez pytania o hasło
```

4. Wgraj pliki i uruchom kontener:

```
# [WSL] pliki na NAS; katalog na bind mount trzeba utworzyć ręcznie (Docker w DSM go nie zakłada)
ssh nas 'mkdir -p /volume1/docker/pihole/etc-pihole'
scp -O nas/pihole/compose.yaml nas:/volume1/docker/pihole/compose.yaml

# [WSL] hasło do .env bez zapisu w historii; /volume1/docker ma ACL rwx dla wszystkich,
# więc zdejmujemy ACL z .env (wynik ma pokazać -rw------- bez "+"); hasło bez znaku '
read -rsp "Hasło do panelu Pi-hole: " P; echo
printf "PIHOLE_PASSWORD='%s'\n" "$P" | ssh nas 'cd /volume1/docker/pihole && umask 077 && cat > .env && synoacltool -del .env >/dev/null 2>&1; chmod 600 .env; ls -l .env'
unset P

# [NAS] start (sudo zapyta o hasło DSM). sudo w DSM nie ma /usr/local/bin w PATH,
# a Container Manager dostarcza osobne docker-compose (bez wtyczki "docker compose")
ssh -t nas 'cd /volume1/docker/pihole && sudo /usr/local/bin/docker-compose up -d && sudo /usr/local/bin/docker ps --filter name=pihole'
```

Jeśli start kończy się błędem „port 53 already in use”, sprawdź, co zajmuje port: `ssh -t nas 'sudo netstat -tulpn | grep :53'` (zwykle pakiet DNS Server w DSM, który trzeba wyłączyć).

```
# [WSL] test bezpośrednio na Pi-hole
dig +short @$NAS_IP dayplanner-dev.home.lan    # 192.168.10.20
dig +short @$NAS_IP grafana.home.lan           # 192.168.10.246
dig +short @$NAS_IP github.com                 # publiczny adres (upstream działa)
```

5. [przeglądarka] Router → DHCP → serwer DNS: `192.168.10.220`. Odnów dzierżawę na laptopie:

```
# [PowerShell admin]
ipconfig /renew
Resolve-DnsName dayplanner-dev.home.lan
```

```
# [WSL] WSL (NAT) pyta DNS przez Windows, więc po zmianie w routerze widzi też nazwy home.lan
getent hosts k3s.home.lan
```

Panel: http://nas.home.lan:8053/admin

### Krok 3 — VM w Virtual Machine Manager

1. [przeglądarka] DSM → Centrum pakietów → Virtual Machine Manager (wymaga wolumenu Btrfs).
2. [przeglądarka] Utwórz VM: Ubuntu Server 24.04 LTS (ISO), 2 vCPU, 4 GB RAM, dysk 40 GB, sieć mostkowana. IP `192.168.10.20` przez rezerwację DHCP.
3. Podczas instalacji Ubuntu włącz OpenSSH i zaimportuj klucz (wklej zawartość `~/.ssh/homelab_ed25519.pub`).
4. Po instalacji:

```
# [WSL] logowanie (jeśli klucza nie dodałeś w instalatorze, najpierw: ssh-copy-id -i ~/.ssh/homelab_ed25519.pub k3s)
ssh k3s 'hostname && free -m'

# [VM k3s] swap off, aktualizacje, agent gościa
ssh -t k3s 'sudo swapoff -a && sudo sed -i "/\sswap\s/s/^/#/" /etc/fstab && \
  sudo apt-get update && sudo apt-get -y upgrade && \
  sudo apt-get install -y qemu-guest-agent unattended-upgrades && \
  sudo systemctl enable --now qemu-guest-agent'
```

### Krok 4 — instalacja K3s

Skrypt `nas/k3s-vm/install-k3s.sh` instaluje K3s z kanału stable z wbudowanym Traefikiem (porty 80/443 na IP VM), szyfrowaniem Secretów i logiem audytu.

```
# [WSL]
scp nas/k3s-vm/install-k3s.sh k3s:
ssh -t k3s 'sudo bash install-k3s.sh'
```

### Krok 5 — kubeconfig w WSL

```
# [WSL] kubeconfig admina (plik na VM jest tylko dla roota, więc kopiujemy go przez katalog domowy)
mkdir -p ~/.kube
ssh -t k3s 'sudo install -m 600 -o "$USER" /etc/rancher/k3s/k3s.yaml ~/k3s.yaml'
scp k3s:k3s.yaml ~/.kube/config && ssh k3s 'rm -f ~/k3s.yaml'
sed -i 's/127.0.0.1/k3s.home.lan/' ~/.kube/config && chmod 600 ~/.kube/config
kubectl get nodes -o wide

# [WSL] osobny kubeconfig tylko do odczytu dla MCP
kubectl apply -f nas/k3s-vm/mcp-readonly.yaml
bash nas/k3s-vm/make-mcp-kubeconfig.sh        # → ~/.kube/mcp-readonly.yaml, na końcu wypisuje "no"
```

### Nazwy DNS

| Nazwa | IP | Usługa |
|---|---|---|
| nas.home.lan, docs.home.lan | 192.168.10.220 | DSM, (Outline) |
| k3s.home.lan | 192.168.10.20 | API K3s (Vault: port-forward, bez nazwy DNS) |
| dayplanner-dev.home.lan, dayplanner.home.lan | 192.168.10.20 | aplikacja dev / prod (Traefik, port 80) |
| laptop.home.lan, grafana / prometheus / loki.home.lan | 192.168.10.246 | usługi na laptopie |

WSL generuje `/etc/resolv.conf` wskazujący na Windows, a Windows pyta Pi-hole, więc ręczna edycja `/etc/resolv.conf` (jak w v1) nie jest potrzebna. Jeśli `getent hosts k3s.home.lan` w WSL nic nie zwraca, a `Resolve-DnsName` w Windows działa, uruchom w PowerShell `wsl --shutdown` i otwórz terminal ponownie.

### Weryfikacja fazy 1

- [ ] `kubectl get nodes` z WSL pokazuje węzeł Ready
- [ ] `kubectl -n kube-system get pods` pokazuje traefik Running
- [ ] `nslookup dayplanner-dev.home.lan` zwraca 192.168.10.20 (z Windows i z WSL)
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

```
# [WSL] testy, obraz i aplikacja lokalnie
make lint test
make run                                  # zostaw uruchomione
# [WSL] drugi terminal
curl -s localhost:8080/ | jq              # "commit": "<sha>", "environment": "local"
curl -s localhost:8080/health
make scan                                 # Trivy: CVE HIGH/CRITICAL w obrazie
```

### Krok 2 — CI (`.github/workflows/ci.yaml`)

| Zdarzenie | Job `test` | Job `build` |
|---|---|---|
| pull_request | ruff, pytest + coverage, SonarQube Cloud | build bez push, skan Grype |
| push na main | jak wyżej | push do GHCR (`main-<run>-<sha7>`, `sha-<sha>`), Grype → Security, SBOM, cosign keyless |

Najważniejsze poprawki względem v1:
- tag obrazu nadaje `docker/metadata-action` (składnia `github.sha::7` z v1 nie istnieje w GitHub Actions);
- skan i podpis używają digestu z wyjścia `steps.build.outputs.digest` (krok build ma `id: build`);
- wszystkie joby działają na `ubuntu-latest`.

Pierwszy przebieg przez PR (ruleset jeszcze nie istnieje, więc kolejność kroków ma znaczenie):

```
# [WSL]
git switch -c ci/first-run
git commit --allow-empty -m "ci: first pipeline run"
git push -u origin ci/first-run
gh pr create --fill
gh pr checks --watch                      # test + build (bez push)
gh pr merge --squash --delete-branch
git switch main && git pull

# [WSL] przebieg na main publikuje obraz
gh run watch "$(gh run list --branch main --workflow CI --limit 1 --json databaseId -q '.[0].databaseId')"
gh api "/users/$GH_USER/packages/container/dayplanner/versions" -q '.[].metadata.container.tags'
```

### Krok 3 — publiczny pakiet w GHCR

[przeglądarka] Widoczność pakietu nie ma endpointu w API dla kont osobistych, więc zmień ją w UI. Adres strony:

```
# [WSL]
echo "https://github.com/users/$GH_USER/packages/container/dayplanner/settings"
# Danger Zone → Change visibility → Public. Test anonimowego pobrania:
docker logout ghcr.io; docker pull "ghcr.io/$GH_USER/dayplanner:sha-$(git rev-parse origin/main)"
```

### Krok 4 — bootstrap Flux

Bootstrap robi commit bezpośrednio na `main`, więc uruchamiasz go przed włączeniem rulesetu. Token z `gh` wystarczy na czas bootstrapu, bo Flux dalej używa własnego deploy key.

```
# [WSL]
flux check --pre
GITHUB_TOKEN=$(gh auth token) flux bootstrap github \
  --owner="$GH_USER" --repository=dayplanner --personal \
  --branch=main --path=clusters/nas \
  --read-write-key \
  --components-extra=image-reflector-controller,image-automation-controller
git pull                                   # pobierz clusters/nas/flux-system/
flux check
flux get kustomizations                    # flux-system, dayplanner-dev
```

Flux zaczyna stosować `clusters/nas/kustomization.yaml`: namespaces, `dayplanner-dev` i image automation.

Czego się spodziewać zaraz po bootstrapie:
- Dwa commity bootstrapu („Add Flux … manifests”) nie mają `[skip ci]`, więc CI zbuduje z nich obrazy `main-<run>-<sha7>`. Flux od razu wdroży najnowszy i sam zrobi commit `chore(deploy): update images [skip ci]`. To normalne.
- `imagepolicy/dayplanner-prod` ma stan `False` z komunikatem „version list argument cannot be empty”, dopóki nie istnieje żaden tag `vX.Y.Z` (Faza 4).
- Jeśli `mise upgrade flux2` zgłasza „ignored by minimum_release_age”, mise celowo czeka 24 h z instalacją świeżego wydania. Wersja o jedną poprawkę starsza przechodzi `flux check --pre`.

### Krok 5 — ruleset dla main

Zasady:
- PR wymagany, 0 zatwierdzeń (przy pracy solo nie możesz zatwierdzić własnego PR-a; wymóg 1 zatwierdzenia z v1 zablokowałby każdy merge);
- wymagane checki `test` i `build`, liniowa historia, zakaz force push i usuwania gałęzi;
- wyjątek dla deploy keys, żeby Flux mógł commitować tagi obrazów.

```
# [WSL]
gh api -X POST "repos/$GH_USER/dayplanner/rulesets" --input - <<'EOF'
{
  "name": "main",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
  "bypass_actors": [ { "actor_id": null, "actor_type": "DeployKey", "bypass_mode": "always" } ],
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "required_linear_history" },
    { "type": "pull_request", "parameters": {
        "required_approving_review_count": 0,
        "dismiss_stale_reviews_on_push": false,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "required_review_thread_resolution": false } },
    { "type": "required_status_checks", "parameters": {
        "strict_required_status_checks_policy": false,
        "required_status_checks": [ { "context": "test" }, { "context": "build" } ] } }
  ]
}
EOF
gh api "repos/$GH_USER/dayplanner/rulesets" -q '.[] | [.id, .name, .enforcement] | @tsv'
```

Jeśli API odrzuci wpis `DeployKey`, utwórz ruleset bez `bypass_actors`, a wyjątek dodaj w UI: Settings → Rules → main → Bypass list → Add bypass → Deploy keys.

### Krok 6 — jak działa deploy na dev

1. CI publikuje obraz `main-42-a1b2c3d`.
2. `ImagePolicy dayplanner-dev` wybiera najwyższy numer runu.
3. `ImageUpdateAutomation` commituje nowy tag do `k8s/overlays/dev/kustomization.yaml` (znacznik `$imagepolicy`) z dopiskiem `[skip ci]`.
4. Kustomization `dayplanner-dev` stosuje zmianę i czeka na Ready (`wait: true`). Nieudany rollout oznacza stan NotReady, a stare pody dalej obsługują ruch (`maxUnavailable: 0`).

```
# [WSL] wymuś skan zamiast czekać na interwał
flux reconcile image repository dayplanner
flux reconcile image update dayplanner
flux get images all                        # ImagePolicy dayplanner-dev → main-<run>-<sha7>
git pull && git log -1 --format='%an: %s'  # fluxcdbot: chore(deploy): update images [skip ci]
flux reconcile kustomization dayplanner-dev --with-source
kubectl -n dev get pods,ingress
curl -s http://dayplanner-dev.home.lan/ | jq
```

Diagnostyka, gdy coś nie działa:

```
# [WSL]
flux get all -A --status-selector ready=false
flux logs --level=error --since=30m
kubectl -n dev describe pod -l app=dayplanner | tail -20
kubectl -n dev get events --sort-by=.lastTimestamp | tail
```

### Weryfikacja fazy 2

- [ ] PR uruchamia `test` i `build` (bez push), a wyniki Grype są widoczne w PR
- [ ] Merge do main publikuje obraz w GHCR z tagami `main-<run>-<sha7>` i `sha-<sha>`
- [ ] W historii repo pojawia się commit `chore(deploy): update images [skip ci]` od fluxcdbot
- [ ] `curl http://dayplanner-dev.home.lan/` zwraca JSON z pełnym SHA commita i `"environment": "dev"`

## Faza 3 — Bezpieczeństwo: Vault, ESO, skanowanie, podpisy (14–22 gru)

### Cel fazy

Żaden sekret nie leży w repo ani w zmiennych CI. Obrazy są skanowane, mają SBOM i podpis weryfikowalny w klastrze.

### Krok 1 — Vault i ESO instaluje Flux

Vault i External Secrets Operator to HelmRelease w repo, a nie `helm install`. Dzięki temu cały stan klastra jest w Gicie, Flux pilnuje wersji, a Renovate proponuje aktualizacje chartów.

| Plik | Co robi |
|---|---|
| `k8s/platform/controllers/` | namespace'y `security` i `external-secrets`, HelmRepository, HelmRelease `vault` (standalone, PVC 1 Gi, bez Ingressa) i `external-secrets` (z CRD) |
| `k8s/platform/config/cluster-secret-store.yaml` | ClusterSecretStore `vault` (auth kubernetes, rola `eso`) |
| `clusters/nas/platform.yaml` | Kustomizations `platform-controllers` → `platform-config` (`dependsOn`) |

Vault nie ma Ingressa. Z laptopa łączysz się przez `kubectl port-forward`, więc tokeny nie idą otwartym HTTP przez LAN.

```
# [WSL] po merge PR z platformą
flux reconcile kustomization flux-system --with-source
flux get kustomizations                     # platform-controllers True, platform-config True
flux get helmreleases -A                    # vault, external-secrets: Ready True
kubectl -n security get pods                # vault-0 0/1 Running — zapieczętowany, to normalne
kubectl -n external-secrets get pods        # 3 pody Running
```

Inicjalizacja (jednorazowo) i odpieczętowanie. Klucz i root token trafiają do pliku tylko dla Ciebie (`umask 077`):

```
# [WSL]
(umask 077; kubectl -n security exec vault-0 -- vault operator init -key-shares=1 -key-threshold=1 -format=json > ~/vault-init.json)
kubectl -n security exec vault-0 -- vault operator unseal "$(jq -r '.unseal_keys_b64[0]' ~/vault-init.json)"
kubectl -n security get pod vault-0         # 1/1 Running
```

Przenieś `unseal_keys_b64[0]` i `root_token` z `~/vault-init.json` do menedżera haseł. Plik usuń dopiero po kroku 2 (`shred -u ~/vault-init.json`).

> **Vault 2.x: klucz unseal nie wystarczy do odzyskania dostępu.** Od wersji 2.0.0 (CVE-2026-5807) `sys/generate-root` wymaga ważnego tokenu. Po utracie wszystkich tokenów trzeba tymczasowo zmienić konfigurację serwera (procedura niżej, „Odzyskiwanie root tokenu”). Dlatego root token zostaje ważny i leży w menedżerze haseł obok klucza unseal.

CLI z laptopa przez port-forward (drugi terminal, zostaw uruchomiony na czas pracy):

```
# [WSL] terminal 2
kubectl -n security port-forward svc/vault 8200:8200

# [WSL] terminal 1
export VAULT_ADDR=http://127.0.0.1:8200
export VAULT_TOKEN=$(jq -r .root_token ~/vault-init.json)
# po usunięciu pliku: read -rsp "Vault token: " VAULT_TOKEN && echo && export VAULT_TOKEN
vault status                               # Sealed: false
```

UI jest pod http://127.0.0.1:8200/ui, dopóki działa port-forward.

Po restarcie poda (aktualizacja chartu, restart VM) Vault jest zapieczętowany i trzeba ponowić `unseal`. To świadomy kompromis w homelabie, bo auto-unseal wymaga KMS. Do tego czasu ESO nie odświeża sekretów, ale istniejące Secrety w K8s działają dalej.

```
# [WSL] 1) odpieczętowanie (klucz wklejasz z menedżera haseł)
kubectl -n security exec -it vault-0 -- vault operator unseal

# [WSL] 2) ESO ponawia logowanie coraz rzadziej (podczas sealed dostawał 503), więc wymuś walidację
kubectl annotate clustersecretstore vault force-sync=$(date +%s) --overwrite
kubectl get clustersecretstore vault        # STATUS Valid, READY True

# [WSL] 3) terminal 2: port-forward kończy się razem ze starym podem — uruchom ponownie
kubectl -n security port-forward svc/vault 8200:8200

# [WSL] 4) terminal 1: logowanie (root token z menedżera haseł)
export VAULT_ADDR=http://127.0.0.1:8200
read -rsp "Vault token: " VAULT_TOKEN && echo && export VAULT_TOKEN
vault token lookup | grep policies          # [root]
```

Klucz unseal i token to dwie niezależne rzeczy. Klucz odszyfrowuje dane Vault po restarcie i nikogo nie loguje. Token loguje i określa uprawnienia, ale nie otworzy zapieczętowanego Vault. Restart poda niczego nie unieważnia, a `shred` usuwa tylko plik, nie klucz ani token. Wyciek któregoś z nich naprawia rotacja: `vault operator rekey` (nowy klucz unseal) albo `vault token create -policy=root`, a potem `vault token revoke` starego tokenu.

### Krok 2 — sekrety i polityki

> **Nie wklejaj wierszy z `read` razem z innymi poleceniami.** `read` czyta z terminala, więc zabiera kolejne wklejone wiersze jako wpisywaną wartość. Do Vault trafia wtedy tekst polecenia zamiast klucza, a pozostałe polecenia wykonują się bez kontroli. Każdy blok poniżej wklejaj osobno, a wiersze z `read` pojedynczo.

```
# [WSL] 1) silnik kv (port-forward działa, VAULT_ADDR i VAULT_TOKEN ustawione w kroku 1)
vault secrets enable -path=kv kv-v2
```

```
# [WSL] 2) klucz dev — wklej sam ten wiersz, potem wpisz klucz
read -rsp "Groq API key (dev): " K && echo && vault kv put kv/dayplanner/dev groq_api_key="$K"; unset K
```

```
# [WSL] 3) klucz prod — wklej sam ten wiersz, potem wpisz klucz
read -rsp "Groq API key (prod): " K && echo && vault kv put kv/dayplanner/prod groq_api_key="$K"; unset K
```

```
# [WSL] 4) polityki i auth kubernetes (bez read, można wkleić w całości)
vault policy write eso-dayplanner - <<'EOF'
path "kv/data/dayplanner/*" { capabilities = ["read"] }
EOF
vault policy write mcp-readonly - <<'EOF'
path "kv/metadata/*" { capabilities = ["list"] }
EOF

# Vault działa w klastrze, więc do weryfikacji tokenów ESO używa własnego ServiceAccount
# (chart nadaje mu rolę system:auth-delegator)
vault auth enable kubernetes
vault write auth/kubernetes/config kubernetes_host=https://kubernetes.default.svc
vault write auth/kubernetes/role/eso \
  bound_service_account_names=external-secrets \
  bound_service_account_namespaces=external-secrets \
  policies=eso-dayplanner ttl=1h

kubectl get clustersecretstore vault        # STATUS Valid, READY True (odświeżenie do ~1 min)
```

```
# [WSL] 5) token dla MCP prosto do ~/.config/mcp/env (plik tworzy tools/mcp/install.sh)
MCP_TOKEN=$(vault token create -policy=mcp-readonly -period=720h -display-name=mcp -field=token)
sed -i "s|^VAULT_TOKEN=.*|VAULT_TOKEN=$MCP_TOKEN|" ~/.config/mcp/env; unset MCP_TOKEN
```

```
# [WSL] 6) dopiero gdy klucz unseal i root token są w menedżerze haseł
shred -u ~/vault-init.json
```

Root token zostaje ważny. Unieważnienie go w Vault 2.x odcina dostęp, jeśli nie ma innego tokenu z uprawnieniami `sudo` (patrz niżej). Polityka `mcp-readonly` pozwala Claude'owi listować ścieżki bez odczytu wartości. Serwer MCP Vault łączy się przez `VAULT_ADDR=http://127.0.0.1:8200`, więc działa tylko przy uruchomionym port-forward.

#### Odzyskiwanie root tokenu (Vault 2.x)

Gdy żaden token nie działa (`permission denied` / `invalid token`), a masz klucz unseal. Vault 2.x odpowiada 403 na `generate-root` bez tokenu, więc na czas operacji włączasz opcję `enable_unauthenticated_access`. Vault czyta kopię konfiguracji z `/tmp/storageconfig.hcl` w podzie i przeładowuje ją po SIGHUP, więc nie trzeba restartu (Vault się nie zapieczętowuje), a repo, ConfigMap i Flux zostają bez zmian. Restart poda i tak przywraca konfigurację domyślną.

```
# [WSL] 0) port-forward działa w drugim terminalu; nieważny token w zmiennej też daje 403
unset VAULT_TOKEN
export VAULT_ADDR=http://127.0.0.1:8200

# [WSL] 1) tymczasowo zezwól na generate-root bez tokenu
#    printf z \n na początku: plik nie kończy się nową linią, a sklejony wiersz psuje przeładowanie
kubectl -n security exec vault-0 -- sh -c '
f=/tmp/storageconfig.hcl
sed -i -e "s/^disable_mlock = true.*/disable_mlock = true/" -e "/^enable_unauthenticated_access/d" $f
printf "\nenable_unauthenticated_access = [\"generate-root\"]\n" >> $f
kill -HUP $(pgrep -x vault)'
kubectl -n security logs vault-0 --tail=2     # bez "could not reload config"
curl -s -o /dev/null -w 'HTTP %{http_code}\n' $VAULT_ADDR/v1/sys/generate-root/attempt   # HTTP 200
```

```
# [WSL] 2) nowy root token (klucz unseal wklejasz z menedżera haseł)
read -rsp "Unseal key: " U && echo
```

```
# [WSL] 3) generowanie (po kroku 2, osobnym wklejeniem)
vault operator generate-root -cancel 2>/dev/null
INIT=$(vault operator generate-root -init -format=json)
NONCE=$(jq -r .nonce <<<"$INIT"); OTP=$(jq -r .otp <<<"$INIT")
ENC=$(vault operator generate-root -nonce="$NONCE" -format=json "$U" | jq -r .encoded_token)
export VAULT_TOKEN=$(vault operator generate-root -decode="$ENC" -otp="$OTP")
unset U INIT NONCE OTP ENC
vault token lookup | grep policies          # [root]
echo "$VAULT_TOKEN"                         # zapisz w menedżerze haseł
```

```
# [WSL] 4) przywróć domyślne zabezpieczenie
kubectl -n security exec vault-0 -- sh -c 'sed -i "/^enable_unauthenticated_access/d" /tmp/storageconfig.hcl && kill -HUP $(pgrep -x vault)'
curl -s -o /dev/null -w 'HTTP %{http_code}\n' $VAULT_ADDR/v1/sys/generate-root/attempt   # HTTP 403
```

Bez klucza unseal odzyskanie dostępu nie jest możliwe.

### Krok 3 — sekret w aplikacji (ExternalSecret)

ClusterSecretStore ma `path: kv`, więc `remoteRef.key` to `dayplanner/<env>` bez prefiksu (w v1 prefiks się dublował). Ten krok idzie osobnym PR-em dopiero wtedy, gdy ClusterSecretStore jest Ready. Inaczej pod nie wystartuje, bo czeka na Secret.

```
# [WSL] 1) ExternalSecret w każdym overlayu
git switch main && git pull && git switch -c feat/app-secrets
for env in dev prod; do
cat > k8s/overlays/$env/external-secret.yaml <<EOF
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: dayplanner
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
        key: dayplanner/$env
        property: groq_api_key
EOF
(cd k8s/overlays/$env && kustomize edit add resource external-secret.yaml)
done

# [WSL] 2) sekret jako zmienne środowiskowe w Deployment
perl -0pi -e 's/(name: dayplanner-config[^\n]*\n)/$1            - secretRef:\n                name: dayplanner-secrets\n/' k8s/base/deployment.yaml
make k8s-render | grep -A4 envFrom

# [WSL] 3) Kustomization dev ma czekać na platformę (CRD ExternalSecret)
#    w clusters/nas/dayplanner-dev.yaml dopisz w spec:  dependsOn: [{name: platform-config}]

# [WSL] 4) PR → merge → Flux
git add k8s clusters && git commit -m "feat: load app secrets from Vault via ESO"
git push -u origin HEAD && gh pr create --fill && gh pr checks --watch
gh pr merge --squash --delete-branch && git switch main && git pull
flux reconcile kustomization dayplanner-dev --with-source
kubectl -n dev get externalsecret,secret     # SecretSynced, dayplanner-secrets
```

Overlay prod czeka na Fazę 4, ale ExternalSecret jest już w nim gotowy.

### Krok 4 — skanowanie CVE

CI używa Grype (mniej RAM, oficjalna akcja `anchore/scan-action`). Build kończy się błędem przy podatnościach HIGH/CRITICAL, a wyniki trafiają do Security → Code scanning. Lokalnie przed pushem uruchom `make scan` (Trivy w kontenerze, bez instalacji).

### Krok 5 — SBOM i podpis keyless

Job `build` na main generuje SBOM SPDX (`anchore/sbom-action`), podpisuje obraz (`cosign sign`) i dołącza SBOM jako atestację (`cosign attest`). Tożsamość pochodzi z tokenu OIDC GitHub Actions (`permissions: id-token: write`), więc nie ma kluczy do przechowywania. Ręczna weryfikacja:

```
# [WSL] najnowszy obraz z main
IMG="ghcr.io/$GH_USER/dayplanner:sha-$(git rev-parse origin/main)"
ID="https://github.com/$GH_USER/dayplanner/.github/workflows/ci.yaml@refs/heads/main"
ISS=https://token.actions.githubusercontent.com

cosign verify "$IMG" --certificate-identity="$ID" --certificate-oidc-issuer="$ISS" | jq '.[0].optional.Subject'
cosign verify-attestation "$IMG" --type spdxjson \
  --certificate-identity="$ID" --certificate-oidc-issuer="$ISS" \
  | jq -r '.payload' | base64 -d | jq '.predicate.packages | length'   # liczba pakietów w SBOM
```

Alerty CVE z CI:

```
# [WSL]
gh api "repos/$GH_USER/dayplanner/code-scanning/alerts?state=open" -q '.[] | [.rule.severity, .rule.id] | @tsv'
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

- [ ] Restart Vault nie gubi danych: `kubectl -n security delete pod vault-0`, potem `kubectl -n security exec -it vault-0 -- vault operator unseal`, `force-sync` ClusterSecretStore, nowy port-forward i `vault kv metadata get kv/dayplanner/dev`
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

Wymagany recenzent to Ty (możesz zatwierdzać własne wdrożenia, bo `prevent_self_review` jest wyłączone). Wdrożenia dozwolone tylko z tagów `v*`.

```
# [WSL]
gh api -X PUT "repos/$GH_USER/dayplanner/environments/prod" --input - <<EOF
{
  "reviewers": [ { "type": "User", "id": $(gh api user -q .id) } ],
  "prevent_self_review": false,
  "deployment_branch_policy": { "protected_branches": false, "custom_branch_policies": true }
}
EOF
gh api -X POST "repos/$GH_USER/dayplanner/environments/prod/deployment-branch-policies" -f name='v*' -f type=tag
gh api "repos/$GH_USER/dayplanner/environments/prod" -q '{name, rules: [.protection_rules[].type]}'
```

### Krok 2 — pierwsze wydanie

Environment `prod` musi istnieć przed pierwszym tagiem. Inaczej GitHub utworzy je automatycznie bez wymaganego recenzenta i wydanie przejdzie bez akceptacji. Wydanie idzie przed włączeniem prod we Flux. Dzięki temu overlay prod ma już prawdziwy tag, zanim Flux zacznie go wdrażać (placeholder `v0.0.0` skończyłby się błędem ImagePullBackOff).

```
# [WSL] tag na ostatnim commicie main zbudowanym przez CI
#   HEAD to często commit Fluxa "update images [skip ci]" bez obrazu sha-<commit> — release by go nie znalazł
git switch main && git pull
SHA=$(gh run list -w CI -b main -e push -s success -L 1 --json headSha -q '.[0].headSha')
git log --oneline -1 "$SHA"
git tag -a v0.1.0 "$SHA" -m "v0.1.0" && git push origin v0.1.0

# [WSL] zatwierdzenie wdrożenia z CLI (alternatywa: przycisk "Review deployments" w zakładce Actions)
sleep 15
RUN=$(gh run list --workflow Release --limit 1 --json databaseId -q '.[0].databaseId')
ENV_ID=$(gh api "repos/$GH_USER/dayplanner/environments/prod" -q .id)
gh api -X POST "repos/$GH_USER/dayplanner/actions/runs/$RUN/pending_deployments" \
  -F "environment_ids[]=$ENV_ID" -f state=approved -f comment="release v0.1.0"
gh run watch "$RUN"
gh release view v0.1.0

# [WSL] Flux wykrywa v0.1.0 i commituje go do overlay prod
flux reconcile image repository dayplanner && flux reconcile image update dayplanner
git pull && grep newTag k8s/overlays/prod/kustomization.yaml      # newTag: v0.1.0
```

Workflow `release.yaml` nadaje istniejącemu obrazowi `sha-<commit>` tag `v0.1.0` i sprawdza, że digest się nie zmienił, więc podpis pozostaje ważny. Na koniec tworzy GitHub Release z notatkami.

### Krok 3 — włącz prod w Flux

```
# [WSL]
git switch -c feat/enable-prod
sed -i 's|^  # - dayplanner-prod.yaml.*|  - dayplanner-prod.yaml|' clusters/nas/kustomization.yaml
git diff
git commit -am "feat: enable prod environment in Flux"
git push -u origin HEAD && gh pr create --fill && gh pr checks --watch
gh pr merge --squash --delete-branch && git switch main && git pull
flux reconcile kustomization flux-system --with-source
flux get kustomizations                    # dayplanner-prod Ready
kubectl -n prod get pods
curl -s http://dayplanner.home.lan/ | jq
```

### Krok 4 — rollback

Nieudany rollout: nowe pody nie przechodzą readiness, stare dalej obsługują ruch (`maxUnavailable: 0`), a Kustomization ma stan NotReady.

Szybki rollback ręczny (Flux cofnąłby go przy następnej rekoncyliacji, dlatego najpierw go wstrzymujesz):

```
# [WSL]
flux suspend kustomization dayplanner-prod
kubectl -n prod rollout history deployment/dayplanner
kubectl -n prod rollout undo deployment/dayplanner
kubectl -n prod rollout status deployment/dayplanner
```

Rollback w modelu GitOps (docelowy). Wstrzymanie image automation zatrzymuje też aktualizacje dev, bo obie polityki obsługuje jedna automatyzacja.

```
# [WSL] 1) wstrzymaj automatyczne tagi i przywróć poprzednią wersję przez PR
PREV=v0.1.0
flux suspend image update dayplanner
git switch main && git pull && git switch -c fix/rollback-prod
perl -pi -e "s/newTag: v[0-9.]+/newTag: $PREV/" k8s/overlays/prod/kustomization.yaml
git commit -am "fix: roll back prod to $PREV"
git push -u origin HEAD && gh pr create --fill && gh pr checks --watch
gh pr merge --squash --delete-branch && git switch main && git pull
flux resume kustomization dayplanner-prod 2>/dev/null; flux reconcile kustomization dayplanner-prod --with-source

# [WSL] 2) po naprawie: nowa wersja i wznowienie automatyki
git tag -a v0.1.2 -m "v0.1.2" && git push origin v0.1.2   # + zatwierdzenie jak w kroku 2
flux resume image update dayplanner
```

### Krok 5 — NetworkPolicy

Plik `k8s/base/networkpolicy.yaml` jest wspólny dla dev i prod:
- domyślnie blokuje cały ruch przychodzący i wychodzący (`default-deny`);
- wpuszcza ruch tylko z Traefika (kube-system) na port 8080;
- pozwala wychodzić do DNS klastra i na HTTPS do internetu (np. Groq API), ale bez dostępu do sieci 192.168.0.0/16 i pozostałych prywatnych zakresów.

K3s egzekwuje NetworkPolicy (wbudowany kube-router). Testy:

```
# [WSL] z Traefika (przez Ingress): działa
curl -s -o /dev/null -w '%{http_code}\n' http://dayplanner.home.lan/health        # 200
# [WSL] z innego namespace bezpośrednio do serwisu: blokada
kubectl -n default run np-test --rm -it --restart=Never --image=busybox:1.36 -- \
  wget -qO- -T 5 http://dayplanner.prod.svc.cluster.local/health || echo "zablokowane: OK"
# [WSL] wyjście z poda do LAN: blokada
kubectl -n prod exec deploy/dayplanner -- python -c \
  "import urllib.request;urllib.request.urlopen('http://192.168.10.220:5000',timeout=5)" || echo "LAN zablokowany: OK"
```

### Weryfikacja fazy 4

- [ ] Tag `v0.1.0` czeka na zatwierdzenie w zakładce Actions
- [ ] Po zatwierdzeniu `curl http://dayplanner.home.lan/` zwraca `"environment": "prod"`, a `kubectl -n prod get pods` pokazuje 2 repliki
- [ ] Digest obrazu na prod jest identyczny jak na dev (`kubectl get pod -o jsonpath='{..imageID}'`)
- [ ] Zły endpoint w probe: rollout nie przechodzi, stara wersja dalej odpowiada
- [ ] Testy NetworkPolicy z kroku 5: ruch z Ingress działa, z innego namespace i do LAN jest blokowany

## Faza 5 — SonarQube Cloud i Kyverno (4–9 sty)

### Krok 1 — SonarQube Cloud

1. [przeglądarka] sonarcloud.io → zaloguj przez GitHub → Analyze new project → zaimportuj organizację (klucz organizacji = Twój login) i repo dayplanner.
2. [przeglądarka] Projekt → Administration → Analysis Method: wyłącz Automatic Analysis (analiza idzie z CI, z pokryciem testami).
3. [przeglądarka] My Account → Security → Generate Token. Skopiuj token.
4. Sekret w GitHub i sprawdzenie konfiguracji:

```
# [WSL]
gh secret set SONAR_TOKEN --repo "$GH_USER/dayplanner"     # wklej token
grep -E 'organization|projectKey' sonar-project.properties  # <login> i <login>_dayplanner
# token także dla MCP SonarQube
read -rsp "SONAR token: " T && echo && sed -i "s|^SONARQUBE_TOKEN=.*|SONARQUBE_TOKEN=$T|; s|^SONARQUBE_ORG=.*|SONARQUBE_ORG=$GH_USER|" ~/.config/mcp/env; unset T
```

5. Wymagany check `SonarCloud Code Analysis` nie jest potrzebny, bo job `test` uruchamia skan z `sonar.qualitygate.wait=true`, a niezaliczony gate oblewa `test`, który już jest wymagany w rulesecie.

Quality gate „Sonar way”: pokrycie nowego kodu ≥ 80%, duplikacje ≤ 3%, ocena A, brak nowych krytycznych problemów.

Lokalnie (opcjonalnie) SonarQube na laptopie, do połączenia z rozszerzeniem SonarQube for IDE w trybie connected mode:

```
# [WSL]
cd "$REPO_DIR/laptop" && docker compose --profile sonar up -d
until curl -s localhost:9000/api/system/status | grep -q '"UP"'; do sleep 5; done; echo "SonarQube: http://localhost:9000 (admin/admin)"
```

### Krok 2 — Kyverno przez Flux (najpierw Audit, potem Deny)

Kyverno instaluje Flux jak Vault i ESO: HelmRelease `k8s/platform/controllers/kyverno.yaml` (po 1 replice, bez cleanup-controllera). Polityki w `k8s/policies/` stosuje Kustomization `policies` (`dependsOn: platform-controllers`, bo potrzebuje CRD Kyverno).

Polityki używają typów CEL `policies.kyverno.io/v1` (`ValidatingPolicy`, `ImageValidatingPolicy`). `ClusterPolicy` (`kyverno.io/v1`) jest od Kyverno 1.20 przestarzały i zostanie usunięty.

| Polityka | Typ | Co wymusza |
|---|---|---|
| require-run-as-non-root | ValidatingPolicy | `runAsNonRoot: true` dla każdego kontenera (z kontenera albo z poda) |
| require-resource-limits | ValidatingPolicy | `limits.cpu` i `limits.memory` |
| disallow-latest-tag | ValidatingPolicy | jawny tag lub digest, zakaz `:latest` |
| verify-dayplanner-signature | ImageValidatingPolicy | podpis cosign z workflow `ci.yaml@refs/heads/main`, podmiana tagu na digest |

Wszystkie dotyczą tylko podów w namespace `dev` i `prod`.

```
# [WSL] test offline przed PR-em (Kyverno CLI z mise, podpis sprawdzany w Rekor)
kubectl kustomize k8s/overlays/dev | kubectl create --dry-run=client -o json -f - \
  | jq 'select(.kind=="Deployment") | {apiVersion:"v1",kind:"Pod",metadata:{name:"t",namespace:"dev"},spec:.spec.template.spec}' > /tmp/pod.json
printf 'apiVersion: v1\nkind: Namespace\nmetadata: {name: dev, labels: {kubernetes.io/metadata.name: dev}}\n' > /tmp/ns.yaml
kyverno apply k8s/policies/ --resource /tmp/pod.json --resource /tmp/ns.yaml   # pass: 4, fail: 0
```

1. PR z Kyverno i politykami w trybie `validationActions: [Audit]`: naruszenia trafiają tylko do raportów.
2. Po merge sprawdź, że Kyverno działa, a pody dev/prod spełniają polityki:

```
# [WSL]
flux get helmreleases -A                      # kyverno Ready
kubectl -n kyverno get pods
kubectl get validatingpolicies,imagevalidatingpolicies
kubectl -n dev rollout restart deployment/dayplanner && kubectl -n dev rollout status deployment/dayplanner
kubectl get policyreport -n dev -o wide       # FAIL = 0 dla podów dayplanner
kubectl get policyreport -n prod -o wide
```

3. Drugi PR: `Audit` → `Deny` we wszystkich czterech plikach (`sed -i 's/\[Audit\]/[Deny]/' k8s/policies/*.yaml`). Potem testy odrzucenia:

```
# [WSL] latest + root + brak limitów → odrzucone
kubectl -n dev run t1 --image=nginx:latest
# [WSL] niepodpisany obraz (zbudowany lokalnie, z pominięciem CI) → odrzucony przez verify-dayplanner-signature
gh auth refresh -h github.com -s write:packages,delete:packages
echo "$(gh auth token)" | docker login ghcr.io -u "$GH_USER" --password-stdin
docker build -t "ghcr.io/$GH_USER/dayplanner:unsigned-test" . && docker push "ghcr.io/$GH_USER/dayplanner:unsigned-test"
kubectl -n dev run t2 --image="ghcr.io/$GH_USER/dayplanner:unsigned-test" \
  --overrides='{"spec":{"securityContext":{"runAsNonRoot":true,"runAsUser":10001},"containers":[{"name":"t2","image":"ghcr.io/'"$GH_USER"'/dayplanner:unsigned-test","resources":{"limits":{"cpu":"100m","memory":"64Mi"}}}]}}'
# [WSL] sprzątanie testowego tagu
gh api -X DELETE "/user/packages/container/dayplanner/versions/$(gh api /user/packages/container/dayplanner/versions -q '.[] | select(.metadata.container.tags | index("unsigned-test")) | .id')"
```

Polityki działają przy tworzeniu podów, więc nie ruszają już działających. Webhook Kyverno ma `failurePolicy: Fail`: gdy Kyverno nie działa (np. tuż po restarcie VM), nowe pody w dev/prod czekają, aż wstanie.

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

Stan: backend lokalny (`terraform.tfstate` jest w `.gitignore`) z kopią w Hyper Backup. Terraform uruchamiasz z laptopa, bo GitHub-hosted runner nie dosięgnie Vault w LAN. Zasoby, które już istnieją (repo, Environment, polityki Vault), importujesz, zamiast tworzyć je od nowa.

```
# [WSL] 1) pliki
mkdir -p terraform && cd terraform

cat > providers.tf <<'EOF'
terraform {
  required_version = ">= 1.9"
  required_providers {
    github = { source = "integrations/github", version = "~> 6.0" }
    vault  = { source = "hashicorp/vault", version = "~> 5.0" }
  }
}

variable "github_owner" { type = string }

provider "github" { owner = var.github_owner } # token ze zmiennej GITHUB_TOKEN
provider "vault" {}                            # VAULT_ADDR i VAULT_TOKEN ze środowiska
EOF

cat > github.tf <<'EOF'
data "github_user" "me" { username = var.github_owner }

resource "github_repository" "dayplanner" {
  name                   = "dayplanner"
  visibility             = "public"
  has_issues             = true
  allow_merge_commit     = false
  allow_rebase_merge     = false
  allow_squash_merge     = true
  delete_branch_on_merge = true
  vulnerability_alerts   = true
}

resource "github_repository_environment" "prod" {
  repository  = github_repository.dayplanner.name
  environment = "prod"
  reviewers {
    users = [data.github_user.me.id]
  }
  deployment_branch_policy {
    protected_branches     = false
    custom_branch_policies = true
  }
}
EOF

cat > vault.tf <<'EOF'
resource "vault_policy" "eso_dayplanner" {
  name   = "eso-dayplanner"
  policy = <<-HCL
    path "kv/data/dayplanner/*" { capabilities = ["read"] }
  HCL
}

resource "vault_policy" "mcp_readonly" {
  name   = "mcp-readonly"
  policy = <<-HCL
    path "kv/metadata/*" { capabilities = ["list"] }
  HCL
}
EOF

# [WSL] 2) init + import istniejących zasobów
export GITHUB_TOKEN=$(gh auth token) TF_VAR_github_owner=$GH_USER
export VAULT_ADDR=http://127.0.0.1:8200 VAULT_TOKEN=<token-admin>   # port-forward jak w Fazie 3
terraform init
terraform import github_repository.dayplanner dayplanner
terraform import github_repository_environment.prod dayplanner:prod
terraform import vault_policy.eso_dayplanner eso-dayplanner
terraform import vault_policy.mcp_readonly mcp-readonly

# [WSL] 3) cel: plan bez zmian; różnice usuwasz w kodzie, nie w GitHubie/Vault
terraform fmt && terraform validate
terraform plan
cd "$REPO_DIR"
```

Ćwiczenie: dopisz w `github.tf` zasób `github_repository_ruleset` odpowiadający rulesetowi z Fazy 2 i zaimportuj go (`terraform import github_repository_ruleset.main dayplanner:<id>`, gdzie id pochodzi z `gh api repos/$GH_USER/dayplanner/rulesets`).

### Krok 2 — Ansible

Ansible celuje w VM z Ubuntu, nie w DSM (DSM nie ma standardowego Pythona ani menedżera pakietów).

```
# [WSL] 1) inwentarz i playbook
mkdir -p ansible/playbooks
cat > ansible/inventory.yml <<'EOF'
all:
  hosts:
    k3s:
      ansible_host: 192.168.10.20
      ansible_user: <uzytkownik-vm>
      ansible_ssh_private_key_file: ~/.ssh/homelab_ed25519
EOF

cat > ansible/playbooks/site.yml <<'EOF'
- name: Baseline VM + K3s
  hosts: k3s
  become: true
  tasks:
    - name: Upgrade packages
      ansible.builtin.apt:
        update_cache: true
        cache_valid_time: 3600
        upgrade: safe

    - name: Base packages
      ansible.builtin.apt:
        name: [unattended-upgrades, chrony, qemu-guest-agent]
        state: present

    - name: Disable swap now
      ansible.builtin.command: swapoff -a
      when: ansible_swaptotal_mb > 0
      changed_when: true

    - name: Disable swap in fstab
      ansible.builtin.replace:
        path: /etc/fstab
        regexp: '^([^#].*\sswap\s.*)$'
        replace: '# \1'

    - name: Install K3s (stable)
      ansible.builtin.shell: >
        curl -sfL https://get.k3s.io | INSTALL_K3S_CHANNEL=stable sh -s - server
        --tls-san k3s.home.lan --write-kubeconfig-mode 600 --secrets-encryption
      args:
        creates: /usr/local/bin/k3s

    - name: K3s node is Ready
      ansible.builtin.command: k3s kubectl wait --for=condition=Ready node --all --timeout=120s
      changed_when: false
EOF

# [WSL] 2) połączenie, sucha próba, wykonanie (-K pyta o hasło sudo na VM)
ansible -i ansible/inventory.yml all -m ping
ansible-playbook -i ansible/inventory.yml ansible/playbooks/site.yml -K --check --diff
ansible-playbook -i ansible/inventory.yml ansible/playbooks/site.yml -K

# [WSL] 3) idempotencja: drugi przebieg ma mieć changed=0
ansible-playbook -i ansible/inventory.yml ansible/playbooks/site.yml -K | tail -3

# [WSL] 4) commit
git switch -c feat/iac && git add terraform/*.tf terraform/.terraform.lock.hcl ansible && git commit -m "feat: add Terraform and Ansible IaC"
git push -u origin HEAD && gh pr create --fill
```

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

Na laptopie stos Prometheus + Loki + Grafana, a w K3s chart `grafana/k8s-monitoring` (Alloy + kube-state-metrics + logi podów) z celami na laptopie. Values są w `nas/k8s-monitoring-values.yaml`. Ich struktura zależy od wersji chartu, więc przy problemach porównaj z `helm show values grafana/k8s-monitoring`.

```
# [WSL] 1) stos na laptopie
cd "$REPO_DIR/laptop"
(umask 077; openssl rand -base64 24 > .grafana-admin-password) && cat .grafana-admin-password
docker compose --profile obs up -d && docker compose ps
curl -s localhost:9090/-/ready; echo; curl -s localhost:3100/ready; echo

# [WSL] 2) czy NAS widzi laptopa (portproxy + firewall z Fazy 0; jeśli nie, uruchom ponownie wsl-portproxy.ps1)
ssh k3s 'curl -s -m 5 http://laptop.home.lan:9090/-/ready'

# [WSL] 3) Alloy w K3s
cd "$REPO_DIR"
helm repo add grafana https://grafana.github.io/helm-charts && helm repo update
helm install k8s-monitoring grafana/k8s-monitoring -n monitoring --create-namespace \
  -f nas/k8s-monitoring-values.yaml --wait
kubectl -n monitoring get pods

# [WSL] 4) dane dochodzą
curl -s 'localhost:9090/api/v1/query?query=count(kube_pod_info)' | jq '.data.result[0].value[1]'
curl -s -G localhost:3100/loki/api/v1/labels | jq '.data'
echo "Grafana: http://grafana.home.lan:3000 (admin / hasło z laptop/.grafana-admin-password)"
```

### Pozostałe

- Renovate: [przeglądarka] https://github.com/apps/renovate → Install → wybierz repo dayplanner. Konfiguracja jest w `renovate.json` (pinowanie akcji do digestów, automerge minor/patch dla Pythona). Pierwszy PR „Configure Renovate” scal komendą `gh pr merge --squash <numer>`.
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
# [WSL] 1) instalacja: binarki github-mcp-server i vault-mcp-server, mcp-run, szablon ~/.config/mcp/env
cd "$REPO_DIR"
bash tools/mcp/install.sh
command -v mcp-run                 # ~/.local/bin/mcp-run
```

2. [przeglądarka] Fine-grained PAT dla GitHub MCP: https://github.com/settings/personal-access-tokens/new. Repository access: tylko dayplanner. Uprawnienia: Contents R/W, Issues R/W, Pull requests R/W, Actions R, Code scanning alerts R, Metadata R.

```
# [WSL] 3) tokeny do pliku env (Vault i Sonar dopisują komendy z Faz 3 i 5)
read -rsp "GitHub PAT: " T && echo && sed -i "s|^GITHUB_PERSONAL_ACCESS_TOKEN=.*|GITHUB_PERSONAL_ACCESS_TOKEN=$T|" ~/.config/mcp/env; unset T
stat -c '%a %n' ~/.config/mcp/env  # 600

# [WSL] 4) test każdego serwera: odpowiedź JSON na initialize
for s in kubernetes github filesystem git vault sonarqube prometheus; do
  printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' \
    | timeout 90 mcp-run "$s" 2>/dev/null | head -c 100
  echo "  ← $s"
done
```

```
# [WSL] 5) Claude Desktop: kopia zapasowa istniejącej konfiguracji i nowa wersja
CD="$WIN_HOME/AppData/Roaming/Claude"
mkdir -p "$CD"
[ -f "$CD/claude_desktop_config.json" ] && cp "$CD/claude_desktop_config.json" "$CD/claude_desktop_config.json.bak"
cp tools/mcp/claude_desktop_config.json "$CD/claude_desktop_config.json"
```

Jeśli kopia zapasowa zawierała inne serwery, przenieś je ręcznie do nowego pliku. Instalacja Claude Desktop ze Sklepu Microsoft trzyma konfigurację w `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\`. Po zmianie zamknij Claude Desktop z zasobnika (Quit) i uruchom ponownie.

```
# [WSL] 6) Claude Code w repo czyta .mcp.json (przy pierwszym uruchomieniu zapyta o zgodę na serwery projektu)
cd "$REPO_DIR" && claude mcp list
```

| Serwer | Pakiet (zweryfikowany 25.11.2026) | Uprawnienia |
|---|---|---|
| kubernetes | npm `kubernetes-mcp-server` z `--read-only` | kubeconfig SA z rolą `view` |
| github | `github/github-mcp-server` (oficjalny, binarka) | fine-grained PAT, tylko repo dayplanner |
| filesystem | npm `@modelcontextprotocol/server-filesystem` | `~/projects` |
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

- [ ] Pętla testowa z kroku 4 wypisuje JSON (`{"result":...`) dla każdego serwera
- [ ] Claude Desktop → ikona narzędzi pokazuje 7 serwerów
- [ ] „Pokaż pody w namespace dev” działa, a „usuń pod” jest odrzucone (read-only)
- [ ] Vault MCP listuje ścieżki, ale nie zwraca wartości

## Ściąga: codzienne komendy

```
# [WSL] start dnia: dashboardy na laptopie
cd "$REPO_DIR/laptop" && docker compose --profile obs up -d && cd "$REPO_DIR"

# [WSL] nowa zmiana
git switch main && git pull && git switch -c feature/<nazwa>
make lint test
git add -A && git commit -m "feat: <opis>"
git push -u origin HEAD && gh pr create --fill
gh pr checks --watch && gh pr merge --squash --delete-branch && git switch main && git pull

# [WSL] stan wdrożeń
flux get kustomizations && flux get images all
kubectl get pods -A -l app=dayplanner
curl -s http://dayplanner-dev.home.lan/ | jq

# [WSL] wydanie na prod
git switch main && git pull
git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z
gh run list --workflow Release --limit 1          # zatwierdź: komenda z Fazy 4, krok 2, albo UI

# [WSL] po restarcie NAS/VM
kubectl get nodes && kubectl -n security exec -it vault-0 -- vault operator unseal
kubectl annotate clustersecretstore vault force-sync=$(date +%s) --overwrite
flux reconcile kustomization flux-system --with-source

# [WSL] koniec dnia: zwolnij RAM laptopa
cd "$REPO_DIR/laptop" && docker compose --profile obs --profile sonar --profile ai stop
```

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
