# Optional budget alert across the five lab projects (emails billing admins at 50%, 90%, 100%)
resource "google_billing_budget" "lab" {
  count           = var.monthly_budget_usd > 0 ? 1 : 0
  billing_account = var.billing_account
  display_name    = "${var.project_prefix} Episode 01 lab"

  budget_filter {
    projects = [for p in google_project.tier : "projects/${p.number}"]
  }

  amount {
    specified_amount {
      currency_code = "USD"
      units         = tostring(var.monthly_budget_usd)
    }
  }

  dynamic "threshold_rules" {
    for_each = [0.5, 0.9, 1.0]
    content {
      threshold_percent = threshold_rules.value
    }
  }
}
