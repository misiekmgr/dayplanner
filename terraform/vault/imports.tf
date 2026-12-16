# Zasoby utworzone ręcznie w Fazie 3 (vault secrets enable / policy write / auth enable).
# Jak w terraform/github: bloki zostają, żeby utracony stan dało się odbudować importem.
import {
  to = vault_mount.kv
  id = "kv"
}

import {
  to = vault_policy.eso_dayplanner
  id = "eso-dayplanner"
}

import {
  to = vault_policy.mcp_readonly
  id = "mcp-readonly"
}

import {
  to = vault_auth_backend.kubernetes
  id = "kubernetes"
}

import {
  to = vault_kubernetes_auth_backend_config.this
  id = "auth/kubernetes/config"
}

import {
  to = vault_kubernetes_auth_backend_role.eso
  id = "auth/kubernetes/role/eso"
}
