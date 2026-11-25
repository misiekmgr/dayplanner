# dayplanner

Aplikacja Flask do nauki GitHub Actions i GitOps: CI na GitHub-hosted runners, obrazy w GHCR,
wdrożenia przez Flux na K3s (Synology DS920+), ciężkie narzędzia na laptopie.

- **Plan i instrukcje krok po kroku:** [docs/ROADMAP.md](docs/ROADMAP.md)
- **Usługi laptopa:** [laptop/compose.yaml](laptop/compose.yaml)
- **NAS (VM K3s, Pi-hole):** [nas/](nas/)
- **Serwery MCP dla Claude:** [tools/mcp/](tools/mcp/)

```bash
mise install                 # narzędzia CLI
make venv && make test       # testy lokalnie
make run                     # http://localhost:8080
```

Przepływ: `feature/*` → PR (test + build) → merge do `main` → obraz `main-<run>-<sha>` → Flux → **dev**
→ `git tag vX.Y.Z` → zatwierdzenie w Environment `prod` → Flux → **prod**.
