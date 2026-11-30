resource "google_sql_database_instance" "orders_pg" {
  project             = google_project.tier["data_mcp"].project_id
  name                = "ep01-orders-pg"
  region              = var.region
  database_version    = "POSTGRES_15"
  deletion_protection = false

  settings {
    tier = "db-f1-micro"

    # Door 3 (Episode 01, Figure 20): Private Service Connect, no VPC peering, no public IP.
    # MCP Toolbox reaches it through a Cloud SQL Auth Proxy sidecar run with --psc --auto-iam-authn.
    ip_configuration {
      ipv4_enabled = false
      psc_config {
        psc_enabled               = true
        allowed_consumer_projects = [google_project.tier["net_host"].project_id]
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

  depends_on = [google_project_service.data_mcp]
}

# Consumer side of door 3: one private IP in the services subnet for the database
resource "google_compute_address" "orders_pg_psc" {
  project      = google_project.tier["net_host"].project_id
  name         = "ep01-orders-pg-psc"
  region       = var.region
  subnetwork   = google_compute_subnetwork.services.id
  address_type = "INTERNAL"
  address      = "10.10.2.50"
}

resource "google_compute_forwarding_rule" "orders_pg_psc" {
  project               = google_project.tier["net_host"].project_id
  name                  = "ep01-orders-pg-psc"
  region                = var.region
  network               = google_compute_network.shared_vpc.id
  ip_address            = google_compute_address.orders_pg_psc.id
  target                = google_sql_database_instance.orders_pg.psc_service_attachment_link
  load_balancing_scheme = ""
}

# The Auth Proxy's --psc mode resolves the instance's DNS name, so it needs a private record
resource "google_dns_managed_zone" "orders_pg_psc" {
  project     = google_project.tier["net_host"].project_id
  name        = "ep01-orders-pg-psc"
  dns_name    = google_sql_database_instance.orders_pg.dns_name
  description = "Cloud SQL PSC endpoint for ep01-orders-pg"
  visibility  = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.shared_vpc.id
    }
  }

  depends_on = [google_project_service.net_host_dns]
}

resource "google_dns_record_set" "orders_pg_psc" {
  project      = google_project.tier["net_host"].project_id
  managed_zone = google_dns_managed_zone.orders_pg_psc.name
  name         = google_sql_database_instance.orders_pg.dns_name
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_address.orders_pg_psc.address]
}

resource "google_sql_database" "orders_db" {
  project  = google_project.tier["data_mcp"].project_id
  instance = google_sql_database_instance.orders_pg.name
  name     = "orders"
}

resource "google_bigquery_dataset" "sales" {
  project    = google_project.tier["data_mcp"].project_id
  dataset_id = "sales"
  location   = "US"
  depends_on = [google_project_service.data_mcp]
}

resource "google_bigquery_dataset" "agent_views" {
  project    = google_project.tier["data_mcp"].project_id
  dataset_id = "agent_views"
  location   = "US"
  depends_on = [google_project_service.data_mcp]
}

# Central 400-day security telemetry dataset in gov-hub (T8 chain of custody)
resource "google_bigquery_dataset" "security_telemetry" {
  project                         = google_project.tier["gov_hub"].project_id
  dataset_id                      = "security_telemetry"
  location                        = "US"
  default_table_expiration_ms     = 400 * 24 * 60 * 60 * 1000
  default_partition_expiration_ms = 400 * 24 * 60 * 60 * 1000
  depends_on                      = [google_project_service.gov_hub]
}
