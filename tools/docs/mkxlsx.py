"""Arkusz 'Claude MCP Servers — WSL Configuration v2.xlsx' (tylko stdlib).

Usage: python3 -I tools/docs/mkxlsx.py <output.xlsx>
"""

import sys
import zipfile
from xml.sax.saxutils import escape

out = sys.argv[1]

SHEETS = [
    (
        "MCP Servers",
        [34, 30, 40, 44, 40, 44, 36],
        ["Serwer", "Uruchomienie (Claude Desktop → WSL)", "Pakiet / źródło (zweryfikowane 25.11.2026)",
         "Zmienne w ~/.config/mcp/env (chmod 600)", "Uprawnienia / ograniczenia", "Co Claude może robić",
         "Zmiana względem v1"],
        [
            ["kubernetes", "wsl.exe -d Ubuntu-24.04 -- ~/.local/bin/mcp-run kubernetes",
             "npm: kubernetes-mcp-server (containers/kubernetes-mcp-server), flaga --read-only",
             "MCP_KUBECONFIG (opcjonalnie; domyślnie ~/.kube/mcp-readonly.yaml)",
             "ServiceAccount mcp-readonly z ClusterRole view (bez Secretów); tryb read-only",
             "Pody, logi, eventy, deploymenty, opis zasobów — bez zmian w klastrze",
             "v1: pakiet @kubernetes-mcp-server/mcp-server NIE ISTNIEJE; kubeconfig admina"],
            ["github", "… mcp-run github",
             "github/github-mcp-server (oficjalny, binarka Go; instaluje tools/mcp/install.sh)",
             "GITHUB_PERSONAL_ACCESS_TOKEN (fine-grained PAT, tylko repo dayplanner); GITHUB_TOOLSETS (opcj.)",
             "Toolsety: repos, issues, pull_requests, actions, code_security",
             "Issues, PR-y, przebiegi Actions, alerty code scanning, branche",
             "v1: @modelcontextprotocol/server-github jest ARCHIWALNY"],
            ["filesystem", "… mcp-run filesystem",
             "npm: @modelcontextprotocol/server-filesystem", "PROJECTS_DIR (opcj.; domyślnie ~/projects)",
             "Tylko katalog ~/projects", "Odczyt i zapis plików projektu w WSL", "bez zmian (przypięta wersja)"],
            ["git", "… mcp-run git", "PyPI: mcp-server-git (uvx)", "REPO_DIR (opcj.; domyślnie ~/projects/dayplanner)",
             "Jedno repozytorium", "Historia, diff, branche, blame",
             "v1: pakiet npm @modelcontextprotocol/server-git NIE ISTNIEJE (serwer jest w Pythonie)"],
            ["vault", "… mcp-run vault", "hashicorp/vault-mcp-server (oficjalny, binarka)",
             "VAULT_ADDR=http://127.0.0.1:8200 (kubectl port-forward); VAULT_TOKEN (polityka mcp-readonly)",
             "Polityka: path \"kv/metadata/*\" { capabilities = [\"list\"] } — serwer ma narzędzia zapisu, blokuje je polityka",
             "Listowanie ścieżek sekretów, bez odczytu wartości",
             "v1: @tychota/mcp-server-vault NIE ISTNIEJE; niespójność „odczyt wartości” vs „nie wartości”"],
            ["sonarqube", "… mcp-run sonarqube", "Docker: sonarsource/sonarqube-mcp (oficjalny)",
             "SONARQUBE_TOKEN; SONARQUBE_ORG (Cloud) lub SONARQUBE_URL (lokalny)", "Token użytkownika SonarQube",
             "Issues, quality gate, metryki projektu", "v1: endpoint sonar.home.lan:9000/api/mcp nie istnieje"],
            ["prometheus", "… mcp-run prometheus", "PyPI: prometheus-mcp-server (uvx)",
             "PROMETHEUS_URL=http://localhost:9090", "Tylko zapytania PromQL",
             "Metryki klastra i aplikacji (dane z Alloy)", "v1: @punkpeye/mcp-prometheus NIE ISTNIEJE"],
            ["outline (opcjonalny)", "… mcp-run outline", "PyPI: mcp-outline (uvx)",
             "OUTLINE_API_KEY; OUTLINE_API_URL=http://docs.home.lan/api", "Token API Outline",
             "Wyszukiwanie i odczyt dokumentacji",
             "v1: @outline/mcp-server NIE ISTNIEJE. Rekomendacja v2: docs-as-code w repo zamiast Outline"],
            ["postgres (usunięty)", "—", "(alternatywa: PyPI postgres-mcp --access-mode=restricted)", "—",
             "Użytkownik read-only, gdy aplikacja dostanie bazę", "—",
             "v1: server-postgres ARCHIWALNY; hasło jawnie w args; port 5432 Outline niewystawiony; odpytywanie bazy Outline to antywzorzec"],
        ],
    ),
    (
        "Rozmieszczenie usług",
        [34, 22, 14, 60],
        ["Usługa", "Gdzie", "RAM (ok.)", "Uzasadnienie"],
        [
            ["DSM (system)", "NAS", "1,2 GB", ""],
            ["VM Ubuntu + K3s (limit VM)", "NAS (VMM)", "4 GB",
             "k3s, Traefik, Flux, Kyverno, Vault, ESO, Alloy, dayplanner dev+prod; VM zamiast DSM (brak modułów jądra)"],
            ["Pi-hole v6", "NAS (Docker)", "0,1 GB", "DNS musi działać 24/7"],
            ["Outline + Postgres + Redis", "NAS (Docker) — opcjonalnie", "0,8 GB", "Tylko jeśli wiki zamiast docs-as-code"],
            ["Zapas NAS", "—", "1–1,8 GB", "cache DSM, piki"],
            ["WSL2 (limit .wslconfig)", "Laptop", "10 GB", "Windows + VS Code + przeglądarka: 6 GB"],
            ["Prometheus + Loki + Grafana", "Laptop (profil obs)", "1,2 GB", "Dane z K3s przez Grafana Alloy (remote write)"],
            ["SonarQube + Postgres", "Laptop (profil sonar) — opcjonalnie", "2,5 GB", "CI używa SonarQube Cloud"],
            ["Ollama (model 3–8B)", "Laptop (profil ai)", "4–6 GB", "Celeron J4125 bez GPU jest za wolny"],
            ["Serwery MCP", "Laptop (WSL)", "~0,3 GB", "Uruchamiane przez Claude na żądanie"],
            ["CI (Actions), GHCR, SonarQube Cloud, Renovate", "GitHub", "0", "Darmowe dla publicznego repo"],
        ],
    ),
    (
        "Zmiany v1→v2",
        [22, 40, 44, 50],
        ["Obszar", "v1", "v2", "Powód"],
        [
            ["K3s", "bezpośrednio na DSM", "VM Ubuntu w Virtual Machine Manager", "brak modułów netfilter/cgroup w jądrze DSM"],
            ["Ingress", "ingress-nginx, NodePort 30080/30081", "Traefik z K3s, porty 80/443 IP VM", "ingress-nginx wycofany w 2026; mniej RAM"],
            ["CI", "self-hosted runner na NAS", "GitHub-hosted runners", "zero obciążenia NAS; bezpieczeństwo publicznego repo"],
            ["CD", "kubectl z runnera (push)", "Flux CD (pull, image automation)", "brak kubeconfigu w CI, prawdziwy GitOps"],
            ["Branching", "Git Flow", "trunk-based + tag vX.Y.Z", "prostsza promocja, brak konfliktów"],
            ["Podpisy", "cosign z kluczem w Secrets", "cosign keyless + Kyverno verifyImages", "brak kluczy do rotacji"],
            ["Vault", "tryb dev, token root", "standalone + Kubernetes auth dla ESO", "tryb dev traci dane po restarcie"],
            ["SonarQube", "kontener na NAS", "SonarQube Cloud (+ opcjonalnie laptop)", "RAM NAS"],
            ["Monitoring", "kube-prometheus-stack na NAS", "Alloy na NAS → stos na laptopie", "~2 GB mniej na NAS"],
            ["Git", "Synology Git Server", "GitHub + opcjonalny mirror-backup", "Actions, Environments, code scanning"],
            ["Katalog projektu", "—", "~/projects/dayplanner (ext4 w WSL)", "/mnt/c: wolny git/pytest/docker build, brak bitów wykonywalności"],
            ["MCP", "nieistniejące pakiety, env nie dochodzi do WSL", "zweryfikowane serwery + wrapper mcp-run", "działająca konfiguracja"],
            ["Polityki", "Kyverno blokował własną aplikację", "Deployment zgodny z politykami", "runAsNonRoot, UID 10001"],
            ["NetworkPolicy", "prod tylko z dev, brak DNS", "default-deny + Traefik + DNS/HTTPS", "aplikacja była odcięta"],
            ["Pi-hole", "API /api/customdns (v5), WEBPASSWORD", "FTLCONF_dns_hosts (v6, deklaratywnie)", "API v5 nie istnieje w v6"],
        ],
    ),
]


def col(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def sheet_xml(widths, header, rows):
    cols = "".join(f'<col min="{i+1}" max="{i+1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths))
    out = []
    for ri, row in enumerate([header] + rows):
        cells = []
        for ci, v in enumerate(row):
            style = 1 if ri == 0 else 2
            cells.append(f'<c r="{col(ci)}{ri+1}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{escape(v)}</t></is></c>')
        out.append(f'<row r="{ri+1}">{"".join(cells)}</row>')
    last = f"{col(len(header)-1)}{len(rows)+1}"
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        f"<cols>{cols}</cols><sheetData>{''.join(out)}</sheetData>"
        f'<autoFilter ref="A1:{last}"/></worksheet>'
    )


styles = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
    '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FF1F4E79"/><bgColor indexed="64"/></patternFill></fill></fills>'
    '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
    '<border><left style="thin"><color rgb="FFBFBFBF"/></left><right style="thin"><color rgb="FFBFBFBF"/></right>'
    '<top style="thin"><color rgb="FFBFBFBF"/></top><bottom style="thin"><color rgb="FFBFBFBF"/></bottom><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'
)

n = len(SHEETS)
ct = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
    + "".join(f'<Override PartName="/xl/worksheets/sheet{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(n))
    + "</Types>"
)
rels = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'
)
wb = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
    + "".join(f'<sheet name="{escape(s[0])}" sheetId="{i+1}" r:id="rId{i+1}"/>' for i, s in enumerate(SHEETS))
    + "</sheets><definedNames>"
    + "".join(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">\'{s[0]}\'!$A$1:${col(len(s[2])-1)}${len(s[3])+1}</definedName>' for i, s in enumerate(SHEETS))
    + "</definedNames></workbook>"
)
wbrels = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    + "".join(f'<Relationship Id="rId{i+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i+1}.xml"/>' for i in range(n))
    + f'<Relationship Id="rId{n+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'
)

with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", ct)
    z.writestr("_rels/.rels", rels)
    z.writestr("xl/workbook.xml", wb)
    z.writestr("xl/_rels/workbook.xml.rels", wbrels)
    z.writestr("xl/styles.xml", styles)
    for i, (_, w, h, r) in enumerate(SHEETS):
        z.writestr(f"xl/worksheets/sheet{i+1}.xml", sheet_xml(w, h, r))
print("wrote", out)
