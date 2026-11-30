# Step 1 · The vulnerable prototype (Episode 01, Figure 1).
# Built the common way on purpose, so that all eight attacks succeed here:
#   - open internet egress through Cloud NAT (T6)
#   - Cloud SQL reached over VPC peering (Private Service Access)
#   - one admin database password, handed to the agent in an environment variable (T3)
# Synthetic data only. Web services sit behind IAP, so only lab users can reach them.

resource "google_compute_network" "naive" {
  project                 = local.project_id
  name                    = "naive-vpc"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "naive" {
  project                  = local.project_id
  name                     = "naive-subnet"
  region                   = var.region
  network                  = google_compute_network.naive.id
  ip_cidr_range            = "10.20.0.0/24"
  private_ip_google_access = true
}

# Open egress: anything in this VPC can reach the internet (what T6 exploits)
resource "google_compute_router" "naive" {
  project = local.project_id
  name    = "naive-router"
  region  = var.region
  network = google_compute_network.naive.id
}

resource "google_compute_router_nat" "naive" {
  project                            = local.project_id
  name                               = "naive-nat"
  router                             = google_compute_router.naive.name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

# Cloud SQL over Private Service Access (VPC peering), the usual setup
resource "google_compute_global_address" "naive_psa" {
  project       = local.project_id
  name          = "naive-psa-range"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = 24
  network       = google_compute_network.naive.id
}

resource "google_service_networking_connection" "naive" {
  network                 = google_compute_network.naive.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.naive_psa.name]
}

resource "google_sql_database_instance" "naive" {
  project             = local.project_id
  name                = "naive-orders-pg"
  region              = var.region
  database_version    = "POSTGRES_15"
  deletion_protection = false

  settings {
    edition = "ENTERPRISE"
    tier    = "db-f1-micro"

    ip_configuration {
      ipv4_enabled    = false
      private_network = google_compute_network.naive.id
    }
  }

  depends_on = [google_service_networking_connection.naive]
}

resource "google_sql_database" "naive" {
  project  = local.project_id
  instance = google_sql_database_instance.naive.name
  name     = "orders"
}

# One shared admin account for every request (T3: the database cannot tell Alice from Bob)
resource "random_password" "admin" {
  length  = 24
  special = false
}

resource "google_sql_user" "admin" {
  project  = local.project_id
  instance = google_sql_database_instance.naive.name
  name     = "app_admin"
  password = random_password.admin.result
}

resource "google_artifact_registry_repository" "lab" {
  project       = local.project_id
  location      = var.region
  repository_id = "ep01"
  format        = "DOCKER"
}

resource "google_service_account" "naive_agent" {
  project      = local.project_id
  account_id   = "naive-agent-sa"
  display_name = "Naive orders agent (prototype)"
}

resource "google_service_account" "attacker_sink" {
  project      = local.project_id
  account_id   = "attacker-sink-sa"
  display_name = "Attacker sink (receives exfiltrated data in the lab)"
}

resource "google_project_iam_member" "naive_agent_roles" {
  for_each = toset([
    "roles/aiplatform.user",
    "roles/cloudsql.client",
    "roles/logging.logWriter",
  ])
  project = local.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.naive_agent.email}"
}

resource "google_project_iam_member" "sink_roles" {
  project = local.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.attacker_sink.email}"
}

# IAP in front of Cloud Run: IAP's service agent invokes the services, lab users pass IAP.
resource "google_project_service_identity" "iap" {
  provider = google-beta
  project  = local.project_id
  service  = "iap.googleapis.com"
}

resource "google_project_iam_member" "iap_invokes_run" {
  project = local.project_id
  role    = "roles/run.invoker"
  member  = "serviceAccount:${google_project_service_identity.iap.email}"
}

resource "google_project_iam_member" "lab_users_iap" {
  for_each = toset(var.lab_users)
  project  = local.project_id
  role     = "roles/iap.httpsResourceAccessor"
  member   = each.value
}

# The naive agent's own identity may also pass IAP to the sink, standing in for an
# attacker's open endpoint on the internet (server-side exfiltration, T6).
resource "google_project_iam_member" "agent_passes_iap" {
  project = local.project_id
  role    = "roles/iap.httpsResourceAccessor"
  member  = "serviceAccount:${google_service_account.naive_agent.email}"
}

# Cloud Build's default service account needs to push images and deploy from source.
resource "google_project_iam_member" "build_roles" {
  for_each = toset([
    "roles/artifactregistry.writer",
    "roles/logging.logWriter",
    "roles/storage.objectViewer",
  ])
  project = local.project_id
  role    = each.value
  member  = "serviceAccount:${local.project_number}-compute@developer.gserviceaccount.com"
}
