resource "google_sql_database_instance" "orders_pg" {
  project             = local.project_ids["data_mcp"]
  name                = "ep01-orders-pg"
  region              = var.region
  database_version    = "POSTGRES_15"
  deletion_protection = false

  settings {
    edition = "ENTERPRISE"
    tier    = "db-f1-micro"

    # Door 3 (Episode 01, Figure 20): Private Service Connect, no VPC peering, no public IP.
    # MCP Toolbox reaches it through a Cloud SQL Auth Proxy sidecar run with --psc --auto-iam-authn.
    ip_configuration {
      ipv4_enabled = false
      psc_config {
        psc_enabled               = true
        allowed_consumer_projects = [local.project_ids["net_host"]]
      }
    }

    database_flags {
      name  = "cloudsql.enable_pgaudit"
      value = "on"
    }

    database_flags {
      name  = "pgaudit.log"
      value = "read,write,function"
    }

    database_flags {
      name  = "cloudsql.iam_authentication"
      value = "on"
    }
  }
}

# Consumer side of door 3: one private IP in the services subnet for the database
resource "google_compute_address" "orders_pg_psc" {
  project      = local.project_ids["net_host"]
  name         = "ep01-orders-pg-psc"
  region       = var.region
  subnetwork   = google_compute_subnetwork.services.id
  address_type = "INTERNAL"
  address      = "10.10.2.50"
}

resource "google_compute_forwarding_rule" "orders_pg_psc" {
  project               = local.project_ids["net_host"]
  name                  = "ep01-orders-pg-psc"
  region                = var.region
  network               = google_compute_network.shared_vpc.id
  ip_address            = google_compute_address.orders_pg_psc.id
  target                = google_sql_database_instance.orders_pg.psc_service_attachment_link
  load_balancing_scheme = ""
}

# The Auth Proxy's --psc mode resolves the instance's DNS name, so it needs a private record
resource "google_dns_managed_zone" "orders_pg_psc" {
  project     = local.project_ids["net_host"]
  name        = "ep01-orders-pg-psc"
  dns_name    = "${trimsuffix(google_sql_database_instance.orders_pg.dns_name, ".")}."
  description = "Cloud SQL PSC endpoint for ep01-orders-pg"
  visibility  = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.shared_vpc.id
    }
  }
}

resource "google_dns_record_set" "orders_pg_psc" {
  project      = local.project_ids["net_host"]
  managed_zone = google_dns_managed_zone.orders_pg_psc.name
  name         = "${trimsuffix(google_sql_database_instance.orders_pg.dns_name, ".")}."
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_address.orders_pg_psc.address]
}

resource "google_sql_database" "orders_db" {
  project  = local.project_ids["data_mcp"]
  instance = google_sql_database_instance.orders_pg.name
  name     = "orders"
}

resource "google_project_service" "data_mcp_secretmanager" {
  project            = local.project_ids["data_mcp"]
  service            = "secretmanager.googleapis.com"
  disable_on_destroy = false
}

# Built-in postgres admin password for the VPC-internal db-setup Cloud Run job (stored in Secret Manager).
resource "random_password" "postgres_admin" {
  length  = 24
  special = false
}

resource "google_sql_user" "postgres_admin" {
  project  = local.project_ids["data_mcp"]
  instance = google_sql_database_instance.orders_pg.name
  name     = "postgres"
  password = random_password.postgres_admin.result
}

resource "google_secret_manager_secret" "pg_admin_password" {
  project   = local.project_ids["data_mcp"]
  secret_id = "ep01-pg-admin-password"

  replication {
    auto {}
  }

  depends_on = [google_project_service.data_mcp_secretmanager]
}

resource "google_secret_manager_secret_version" "pg_admin_password" {
  secret      = google_secret_manager_secret.pg_admin_password.id
  secret_data = random_password.postgres_admin.result
}

resource "google_artifact_registry_repository" "data_mcp" {
  project       = local.project_ids["data_mcp"]
  location      = var.region
  repository_id = "ep01"
  format        = "DOCKER"
}

resource "google_bigquery_dataset" "sales" {
  project    = local.project_ids["data_mcp"]
  dataset_id = "sales"
  location   = "US"
}

resource "google_bigquery_dataset" "agent_views" {
  project    = local.project_ids["data_mcp"]
  dataset_id = "agent_views"
  location   = "US"
}

# Central 400-day security telemetry dataset in gov-hub (T8 chain of custody)
resource "google_bigquery_dataset" "security_telemetry" {
  project                         = local.project_ids["gov_hub"]
  dataset_id                      = "security_telemetry"
  location                        = "US"
  default_table_expiration_ms     = 400 * 24 * 60 * 60 * 1000
  default_partition_expiration_ms = 400 * 24 * 60 * 60 * 1000
}
