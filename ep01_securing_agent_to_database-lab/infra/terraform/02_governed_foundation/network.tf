resource "google_compute_network" "shared_vpc" {
  project                 = local.project_ids["net_host"]
  name                    = "ep01-shared-vpc"
  auto_create_subnetworks = false
  # No route to the internet (Episode 01, Figure 4): Google APIs and Cloud Run are
  # reached through the PSC endpoint below, so the default internet route is not needed.
  delete_default_routes_on_create = true
}

resource "google_compute_shared_vpc_host_project" "host" {
  project    = local.project_ids["net_host"]
  depends_on = [google_compute_network.shared_vpc]
}

resource "google_compute_shared_vpc_service_project" "spokes" {
  for_each = toset(["gov_hub", "agent_runtime", "data_mcp"])

  host_project    = google_compute_shared_vpc_host_project.host.project
  service_project = local.project_ids[each.value]
}

# /26 PSC-I subnet (recommended size when several gateways share the subnet; documented min is /28)
resource "google_compute_subnetwork" "psc_attach" {
  project                  = local.project_ids["net_host"]
  name                     = "ep01-psc-attach-subnet"
  region                   = var.region
  network                  = google_compute_network.shared_vpc.id
  ip_cidr_range            = "10.10.1.0/26"
  private_ip_google_access = true
}

resource "google_compute_subnetwork" "services" {
  project                  = local.project_ids["net_host"]
  name                     = "ep01-services-subnet"
  region                   = var.region
  network                  = google_compute_network.shared_vpc.id
  ip_cidr_range            = "10.10.2.0/24"
  private_ip_google_access = true
}

resource "google_compute_subnetwork" "proxy_only" {
  project       = local.project_ids["net_host"]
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
  project               = local.project_ids["net_host"]
  name                  = "ep01-psc-agw"
  region                = var.region
  connection_preference = "ACCEPT_AUTOMATIC"
  subnetworks           = [google_compute_subnetwork.psc_attach.id]
}

resource "google_dns_managed_zone" "internal_corp" {
  project     = local.project_ids["net_host"]
  name        = "ep01-internal-corp"
  dns_name    = "internal.corp."
  description = "Private DNS zone for internal MCP and ext_proc endpoints"
  visibility  = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.shared_vpc.id
    }
  }
}

resource "google_compute_firewall" "allow_internal_and_hc" {
  project = local.project_ids["net_host"]
  name    = "ep01-allow-internal-hc"
  network = google_compute_network.shared_vpc.id

  allow {
    protocol = "tcp"
    ports    = ["80", "443", "5432", "8080", "8081"]
  }

  source_ranges = ["10.10.0.0/16", "35.191.0.0/16", "130.211.0.0/22"]
}

# Close raw-socket UDP/TCP port 53 egress so workloads cannot bypass the VPC resolver to reach external DNS servers (T6).
resource "google_compute_firewall" "deny_external_dns_egress" {
  project            = local.project_ids["net_host"]
  name               = "ep01-deny-external-dns-egress"
  network            = google_compute_network.shared_vpc.id
  direction          = "EGRESS"
  priority           = 65000
  destination_ranges = ["0.0.0.0/0"]

  deny {
    protocol = "udp"
    ports    = ["53"]
  }

  deny {
    protocol = "tcp"
    ports    = ["53"]
  }
}

# Close DNS tunneling through the VPC metadata resolver (169.254.169.254) (T6):
# An empty authoritative private root zone (".") returns NXDOMAIN for every external hostname
# outside the explicit private zones (googleapis.com, run.app, internal.corp, google.internal,
# and the Cloud SQL PSC instance DNS name), preventing recursive lookups to attacker nameservers.
resource "google_dns_managed_zone" "block_external_dns" {
  project     = local.project_ids["net_host"]
  name        = "ep01-block-external-dns-root"
  dns_name    = "."
  description = "Authoritative empty root zone returning NXDOMAIN for all non-allowlisted external DNS lookups (T6)"
  visibility  = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.shared_vpc.id
    }
  }
}

# Preserve metadata.google.internal resolution alongside the root NXDOMAIN zone.
resource "google_dns_managed_zone" "google_internal" {
  project     = local.project_ids["net_host"]
  name        = "ep01-google-internal"
  dns_name    = "google.internal."
  description = "Preserves metadata.google.internal resolution inside the governed Shared VPC"
  visibility  = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.shared_vpc.id
    }
  }
}

resource "google_dns_record_set" "metadata_google_internal" {
  project      = local.project_ids["net_host"]
  managed_zone = google_dns_managed_zone.google_internal.name
  name         = "metadata.google.internal."
  type         = "A"
  ttl          = 300
  rrdatas      = ["169.254.169.254"]
}

# Log VPC DNS queries (including blocked NXDOMAIN tunneling probes) to Cloud Logging.
resource "google_dns_policy" "vpc_dns_logging" {
  project        = local.project_ids["net_host"]
  name           = "ep01-vpc-dns-logging"
  description    = "Enables Cloud DNS query logging on ep01-shared-vpc to surface T6 DNS tunneling attempts"
  enable_logging = true

  networks {
    network_url = google_compute_network.shared_vpc.id
  }
}

# Door 2 (Episode 01, Figure 20): PSC endpoint for Google APIs and Cloud Run (vpc-sc bundle)
resource "google_compute_global_address" "google_apis_psc" {
  project      = local.project_ids["net_host"]
  name         = "ep01-google-apis-psc"
  purpose      = "PRIVATE_SERVICE_CONNECT"
  address_type = "INTERNAL"
  address      = "10.255.0.10"
  network      = google_compute_network.shared_vpc.id
}

resource "google_compute_global_forwarding_rule" "google_apis_psc" {
  project               = local.project_ids["net_host"]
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
  project     = local.project_ids["net_host"]
  name        = "ep01-psc-${replace(each.key, "_", "-")}"
  dns_name    = each.value
  description = "Routes ${each.value} to the PSC endpoint for Google APIs"
  visibility  = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.shared_vpc.id
    }
  }
}

resource "google_dns_record_set" "psc_google_wildcard" {
  for_each     = local.psc_private_zones
  project      = local.project_ids["net_host"]
  managed_zone = google_dns_managed_zone.psc_google[each.key].name
  name         = "*.${each.value}"
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_global_address.google_apis_psc.address]
}

resource "google_dns_record_set" "psc_google_apex" {
  for_each     = local.psc_private_zones
  project      = local.project_ids["net_host"]
  managed_zone = google_dns_managed_zone.psc_google[each.key].name
  name         = each.value
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_global_address.google_apis_psc.address]
}
