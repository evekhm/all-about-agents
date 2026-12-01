variable "region" {
  type    = string
  default = "us-central1"
}

variable "template_id" {
  type    = string
  default = "ep01-prompt-injection-guard"
}

variable "proxy_only_subnet_cidr" {
  type    = string
  default = "10.10.250.0/24"
}

variable "modelarmor_psc_alb_ip" {
  type    = string
  default = "10.10.2.60"
}
