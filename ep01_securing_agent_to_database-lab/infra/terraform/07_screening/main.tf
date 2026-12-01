# Step 7 · Model Armor + Cloud Sensitive Data Protection (DLP) IAM and Regional HTTPS PSC Backend.
# Model Armor uses a 3-level Regional Endpoint (modelarmor.<region>.rep.googleapis.com), which is NOT
# covered by the global all-apis PSC *.googleapis.com wildcard certificate at 10.255.0.10, and requires HTTPS.
# Expose it privately inside the Shared VPC via a Regional PSC NEG + Regional Internal HTTPS ALB (no NAT, no default route).

resource "google_project_service" "screening_apis" {
  for_each           = toset(["modelarmor.googleapis.com", "dlp.googleapis.com"])
  project            = local.agent_project
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_iam_member" "orders_agent_screening_roles" {
  for_each = toset([
    "roles/modelarmor.user",
    "roles/dlp.user",
  ])
  project    = local.agent_project
  role       = each.value
  member     = "serviceAccount:${local.orders_agent_sa}"
  depends_on = [google_project_service.screening_apis]
}

resource "tls_private_key" "modelarmor_psc" {
  algorithm = "RSA"
  rsa_bits  = 2048
}

resource "tls_self_signed_cert" "modelarmor_psc" {
  private_key_pem = tls_private_key.modelarmor_psc.private_key_pem
  subject {
    common_name = "modelarmor.${var.region}.rep.googleapis.com"
  }
  dns_names             = ["modelarmor.${var.region}.rep.googleapis.com"]
  validity_period_hours = 8760
  is_ca_certificate     = true
  allowed_uses = [
    "key_encipherment",
    "digital_signature",
    "server_auth",
    "cert_signing",
  ]
}

resource "google_secret_manager_secret" "modelarmor_psc_ca" {
  project   = local.agent_project
  secret_id = "ep01-modelarmor-psc-ca-cert"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "modelarmor_psc_ca" {
  secret      = google_secret_manager_secret.modelarmor_psc_ca.id
  secret_data = tls_self_signed_cert.modelarmor_psc.cert_pem
}

resource "google_secret_manager_secret_iam_member" "orders_agent_reads_ma_ca" {
  project   = local.agent_project
  secret_id = google_secret_manager_secret.modelarmor_psc_ca.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${local.orders_agent_sa}"
}

resource "google_compute_region_ssl_certificate" "modelarmor_psc" {
  project     = local.net_project
  name        = "ep01-modelarmor-psc-cert"
  region      = var.region
  private_key = tls_private_key.modelarmor_psc.private_key_pem
  certificate = tls_self_signed_cert.modelarmor_psc.cert_pem
}

resource "google_compute_region_network_endpoint_group" "modelarmor_psc" {
  project               = local.net_project
  name                  = "ep01-modelarmor-psc-neg"
  region                = var.region
  network_endpoint_type = "PRIVATE_SERVICE_CONNECT"
  psc_target_service    = "modelarmor.${var.region}.rep.googleapis.com"
}

resource "google_compute_region_backend_service" "modelarmor_psc" {
  project               = local.net_project
  name                  = "ep01-modelarmor-psc-bs"
  region                = var.region
  load_balancing_scheme = "INTERNAL_MANAGED"
  protocol              = "HTTPS"

  backend {
    group = google_compute_region_network_endpoint_group.modelarmor_psc.id
  }
}

resource "google_compute_region_url_map" "modelarmor_psc" {
  project         = local.net_project
  name            = "ep01-modelarmor-psc-um"
  region          = var.region
  default_service = google_compute_region_backend_service.modelarmor_psc.id
}

resource "google_compute_region_target_https_proxy" "modelarmor_psc" {
  project          = local.net_project
  name             = "ep01-modelarmor-psc-https-proxy"
  region           = var.region
  url_map          = google_compute_region_url_map.modelarmor_psc.id
  ssl_certificates = [google_compute_region_ssl_certificate.modelarmor_psc.id]
}

resource "google_compute_address" "modelarmor_psc_alb" {
  project      = local.net_project
  name         = "ep01-modelarmor-psc-alb-ip"
  region       = var.region
  subnetwork   = "projects/${local.net_project}/regions/${var.region}/subnetworks/ep01-services-subnet"
  address_type = "INTERNAL"
  address      = var.modelarmor_psc_alb_ip
}

resource "google_compute_forwarding_rule" "modelarmor_psc_alb" {
  project               = local.net_project
  name                  = "ep01-modelarmor-psc-alb-fr"
  region                = var.region
  load_balancing_scheme = "INTERNAL_MANAGED"
  ip_protocol           = "TCP"
  port_range            = "443"
  network               = "ep01-shared-vpc"
  subnetwork            = "projects/${local.net_project}/regions/${var.region}/subnetworks/ep01-services-subnet"
  ip_address            = google_compute_address.modelarmor_psc_alb.address
  target                = google_compute_region_target_https_proxy.modelarmor_psc.id
}

resource "google_dns_record_set" "modelarmor_rep" {
  project      = local.net_project
  managed_zone = "ep01-psc-googleapis"
  name         = "modelarmor.${var.region}.rep.googleapis.com."
  type         = "A"
  ttl          = 60
  rrdatas      = [google_compute_address.modelarmor_psc_alb.address]
}
