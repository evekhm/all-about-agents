---
time: 3 min
---

# Words you'll meet

Terraform module
: A folder of `.tf` files that creates one group of cloud resources. Each lab step has one.

Terraform state
: Terraform's record of what it created (`terraform.tfstate`). Kept on your machine; later steps read step 0's state to find the project IDs.

IAP
: Identity-Aware Proxy. Puts a Google sign-in in front of a web service and lets through only the accounts listed in `lab_users`.

Cloud NAT
: Gives private machines a way out to the internet. The prototype has it; the governed network omits it.

Private Service Access (PSA)
: The usual way to give Cloud SQL a private IP. Under the hood it uses VPC peering, which the episode avoids.

Private Service Connect (PSC)
: One private IP in your network that leads to one service, one way, with no peering. The governed side uses it for Google APIs and for Cloud SQL.

DNS tunneling
: Exfiltrating stolen data by encoding it into DNS subdomain queries (such as `<hex>.attacker.example`) through the VPC resolver even when HTTP/TCP internet egress is blocked. Closed in Step 2 with an empty authoritative root DNS zone (`.`), a port-53 egress deny firewall, and Cloud DNS query logging.

MCP Toolbox
: Google's open-source tool server. You write the SQL in a config file; the model only picks a tool and fills in non-authenticated arguments.

Row security (RLS)
: A rule inside the database that filters rows on every query, even when a tool forgets the `WHERE` clause.

Token exchange (RFC 8693)
: Swapping the user's broad sign-in token for a short-lived token locked to one tool server, naming the agent as the actor (`act.sub`).

Cross-App Access (`ID-JAG` / RFC 7523)
: Emerging IETF profile for enterprise IdP-brokered agent-to-tool authorization using an Identity Assertion Authorization Grant (`ID-JAG`) exchanged directly at the resource authorization server.

Synthetic credentials
: Placeholder handles (such as `synthetic:alice@example.com`) passed by the agent to an out-of-process sidecar or off-node gateway (`tokenx-sidecar` / `AgentGateway`), which swaps them for real `Token_obo` credentials on the wire so raw IdP secrets and real tokens never enter the agent container.

Crypto-agility & post-quantum cryptography (PQC)
: Designing TLS clients, Envoy proxies, JWKS verification, and KMS/Tink signing flows so asymmetric algorithms (vulnerable to "store now, decrypt later" harvesting and long-term cryptanalysis) can upgrade cleanly via configuration and key rotation to TLS 1.3 hybrid key exchange (`X25519MLKEM768`) and NIST-standardized PQC algorithms (`ML-KEM`, `ML-DSA`, `SLH-DSA`).

Model Armor
: Google's service that screens prompts, tool outputs, and responses for injection, unsafe URLs, and sensitive data.

MicroVM sandbox
: Hardware-virtualized isolation (such as Cloud Hypervisor in Agent Compute Engine or Agent Substrate on GKE) used when an autonomous agent runs arbitrary shell commands or untrusted code, complementing the wire-level controls built in this lab.
