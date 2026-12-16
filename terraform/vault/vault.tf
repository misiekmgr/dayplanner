# Konfiguracja Vault z Fazy 3. Wartości sekretów (kv/dayplanner/*) i tokeny celowo
# nie są tu zarządzane: trafiłyby jawnym tekstem do terraform.tfstate.

resource "vault_mount" "kv" {
  path    = "kv"
  type    = "kv"
  options = { version = "2" }
}

resource "vault_policy" "eso_dayplanner" {
  name   = "eso-dayplanner"
  policy = <<-EOT
    path "kv/data/dayplanner/*" { capabilities = ["read"] }
  EOT
}

resource "vault_policy" "mcp_readonly" {
  name   = "mcp-readonly"
  policy = <<-EOT
    path "kv/metadata/*" { capabilities = ["list"] }
  EOT
}

resource "vault_auth_backend" "kubernetes" {
  type = "kubernetes"
}

# Vault działa w klastrze: weryfikuje tokeny ESO własnym ServiceAccount (system:auth-delegator).
resource "vault_kubernetes_auth_backend_config" "this" {
  backend         = vault_auth_backend.kubernetes.path
  kubernetes_host = "https://kubernetes.default.svc"
}

resource "vault_kubernetes_auth_backend_role" "eso" {
  backend                          = vault_auth_backend.kubernetes.path
  role_name                        = "eso"
  bound_service_account_names      = ["external-secrets"]
  bound_service_account_namespaces = ["external-secrets"]
  token_policies                   = [vault_policy.eso_dayplanner.name]
  token_ttl                        = 3600
}
