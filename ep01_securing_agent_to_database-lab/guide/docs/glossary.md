---
time: 2 min
---

# Words you'll meet

Terraform module
: A folder of .tf files that creates one group of cloud resources. Each lab step has one.

Terraform state
: Terraform's record of what it created (terraform.tfstate). Kept on your machine; later steps read step 0's state to find the project IDs.

IAP
: Identity-Aware Proxy. Puts a Google sign-in in front of a web service and lets through only the accounts you list (lab_users).

Cloud NAT
: Gives private machines a way out to the internet. The prototype has it; the governed network doesn't.

Private Service Access (PSA)
: The usual way to give Cloud SQL a private IP. Under the hood it's VPC peering, which the episode argues against.

Private Service Connect (PSC)
: One private IP in your network that leads to one service, one way, with no peering. The governed side uses it for Google APIs and for Cloud SQL.

MCP Toolbox
: Google's open-source tool server. You write the SQL in a config file; the model only picks a tool and fills in arguments.

Row security (RLS)
: A rule inside the database that filters rows on every query, even when a tool forgets the WHERE clause.

Token exchange
: Swapping the user's broad sign-in token for a short-lived one locked to one tool server, naming the agent as the actor (RFC 8693).

Model Armor
: Google's service that screens prompts and responses for injection, unsafe URLs and sensitive data.
