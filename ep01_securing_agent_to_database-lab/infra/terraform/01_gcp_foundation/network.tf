resource "google_compute_network" "shared_vpc" {
  project                 = google_project.tier["net_host"].project_id
  name                    = "ep01-shared-vpc"
  auto_create_subnetworks = false
  # No route to the internet (Episode 01, Figure 4): Google APIs and Cloud Run are
  # reached through the PSC endpoint below, so the default internet route is not needed.
  delete_default_routes_on_create = true
  depends_on              = [google_project_service.common]
}

resource "google_compute_shared_vpc_host_project" "host" {
  project    = google_project.tier["net_host"].project_id
  depends_on = [google_compute_network.shared_vpc]
}

resource "google_compute_shared_vpc_service_project" "spokes" {
  for_each = toset(["gov_hub", "agent_runtime", "data_mcp"])

  host_project    = google_compute_shared_vpc_host_project.host.project
  service_project = google_project.tier[each.value].project_id
}

# /26 PSC-I subnet (recommended size when several gateways share the subnet; documented min is /28)
resource "google_compute_subnetwork" "psc_attach" {
  project                  = google_project.tier["net_host"].project_id
  name                     = "ep01-psc-attach-subnet"
  region                   = var.region
  network                  = google_compute_network.shared_vpc.id
  ip_cidr_range            = "10.10.1.0/26"
  private_ip_google_access = true
}

resource "google_compute_subnetwork" "services" {
  project                  = google_project.tier["net_host"].project_id
  name                     = "ep01-services-subnet"
  region                   = var.region
  network                  = google_compute_network.shared_vpc.id
  ip_cidr_range            = "10.10.2.0/24"
  private_ip_google_access = true
}

resource "google_compute_subnetwork" "proxy_only" {
  project       = google_project.tier["net_host"].project_id
  name          = "ep01-proxy-only-subnet"
  region        = var.region
  network       = google_compute_network.shared_vpc.id
  ip_cidr_range = "10.10.3.0/26"
  purpose       = "REGIONAL_MANAGED_PROXY"
  role          = "ACTIVE"
}

# No Cloud NAT on the governed network (Episode 01, option A). If the Agent Gateway is
# shown to need it, add it back on the PSC attachment subnet only.

resource "google_compute_network_attachment" "psc_agw" {
  provider              = google-beta
  project               = google_project.tier["net_host"].project_id
  name                  = "ep01-psc-agw"
  region                = var.region
  connection_preference = "ACCEPT_AUTOMATIC"
  subnetworks           = [google_compute_subnetwork.psc_attach.id]
}

resource "google_dns_managed_zone" "internal_corp" {
  project     = google_project.tier["net_host"].project_id
  name        = "ep01-internal-corp"
  dns_name    = "internal.corp."
  description = "Private DNS zone for internal MCP and ext_proc endpoints"
  visibility  = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.shared_vpc.id
    }
  }

  depends_on = [google_project_service.net_host_dns]
}

resource "google_compute_firewall" "allow_internal_and_hc" {
  project = google_project.tier["net_host"].project_id
  name    = "ep01-allow-internal-hc"
  network = google_compute_network.shared_vpc.id

  allow {
    protocol = "tcp"
    ports    = ["80", "443", "5432", "8080", "8081"]
  }

  source_ranges = ["10.10.0.0/16", "35.191.0.0/16", "130.211.0.0/22"]
}

# Door 2 (Episode 01, Figure 20): PSC endpoint for Google APIs and Cloud Run (vpc-sc bundle)
resource "google_compute_global_address" "google_apis_psc" {
  project      = google_project.tier["net_host"].project_id
  name         = "ep01-google-apis-psc"
  purpose      = "PRIVATE_SERVICE_CONNECT"
  address_type = "INTERNAL"
  address      = "10.255.0.10"
  network      = google_compute_network.shared_vpc.id
}

resource "google_compute_global_forwarding_rule" "google_apis_psc" {
  project               = google_project.tier["net_host"].project_id
  name                  = "ep01apis" # PSC Google APIs endpoint names: 1-20 lowercase letters/digits
  target                = "vpc-sc"
  network               = google_compute_network.shared_vpc.id
  ip_address            = google_compute_global_address.google_apis_psc.id
  load_balancing_scheme = ""
}

locals {
  psc_private_zones = {
    googleapis = "googleapis.com."
    run_app    = "run.app."
  }
}

resource "google_dns_managed_zone" "psc_google" {
  for_each    = local.psc_private_zones
  project     = google_project.tier["net_host"].project_id
  name        = "ep01-psc-${replace(each.key, "_", "-")}"
  dns_name    = each.value
  description = "Routes ${each.value} to the PSC endpoint for Google APIs"
  visibility  = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.shared_vpc.id
    }
  }

  depends_on = [google_project_service.net_host_dns]
}

resource "google_dns_record_set" "psc_google_wildcard" {
  for_each     = local.psc_private_zones
  project      = google_project.tier["net_host"].project_id
  managed_zone = google_dns_managed_zone.psc_google[each.key].name
  name         = "*.${each.value}"
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_global_address.google_apis_psc.address]
}

resource "google_dns_record_set" "psc_google_apex" {
  for_each     = local.psc_private_zones
  project      = google_project.tier["net_host"].project_id
  managed_zone = google_dns_managed_zone.psc_google[each.key].name
  name         = each.value
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_global_address.google_apis_psc.address]
}
