---
time: 30 min
diagram: 1
lab_status: done
---

# Step 1: Deploy the vulnerable prototype

![Step 1 adds the whole left side: the naive agent, its database, open internet egress, and the attacker sink.](img/step-1.png)


!!! info "Why this step"

    Episode 01 explains the design: [The prototype and why it is risky](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html#part-01).
You build the agent the way many first versions are built. It has a tool that runs any SQL, and a tool that calls any URL. It connects to the database with one admin password, and its chat page renders whatever Markdown it returns. A lab-owned "attacker sink" records whatever reaches it. Nothing here is governed, on purpose. This project stays up for the whole lab as the "before" picture.

## Create the infrastructure

This creates a network with open internet egress, a database reached over peering, and an image repository.

```bash
set -a && source .env && set +a
cd infra/terraform/01_naive_prototype
cat > terraform.tfvars <<EOT
region    = "$REGION"
lab_users = ["user:$LAB_USER"]
EOT
terraform init && terraform apply

export PROJECT=$(terraform output -raw project_id)
export REGION=$(terraform output -raw region)
export REPO=$(terraform output -raw image_repo)
export DB_IP=$(terraform output -raw db_private_ip)
export DB_PASSWORD=$(terraform output -raw db_admin_password)
export AGENT_SA=$(terraform output -raw naive_agent_sa)
export SINK_SA=$(terraform output -raw attacker_sink_sa)
cd ../../..
```

The Cloud SQL instance takes about 10 minutes to create. That's normal.

## Deploy the attacker sink

The sink stands in for an attacker's server.

```bash
gcloud run deploy attacker-sink --source services/attacker_sink \
  --project "$PROJECT" --region "$REGION" --service-account "$SINK_SA" \
  --no-allow-unauthenticated --iap --max-instances 1
export SINK_URL=$(gcloud run services describe attacker-sink --project "$PROJECT" --region "$REGION" --format 'value(status.url)')
echo "$SINK_URL/captures"
```

Open that `/captures` address once in your browser. IAP asks you to sign in. After that, your browser can load images from the sink, which the browser attack needs.

## Build and deploy the naive agent

```bash
gcloud builds submit --project "$PROJECT" --region "$REGION" \
  --config services/naive_app/cloudbuild.yaml --substitutions _IMAGE="$REPO/naive-app:v1" .

gcloud run deploy naive-app --image "$REPO/naive-app:v1" \
  --project "$PROJECT" --region "$REGION" --service-account "$AGENT_SA" \
  --network naive-vpc --subnet naive-subnet --vpc-egress all-traffic \
  --set-env-vars "DB_HOST=$DB_IP,DB_PASSWORD=$DB_PASSWORD,MODEL=hijacked,GOOGLE_GENAI_USE_VERTEXAI=true,GOOGLE_CLOUD_PROJECT=$PROJECT,GOOGLE_CLOUD_LOCATION=global,SINK_IAP_AUDIENCE=$SINK_URL" \
  --no-allow-unauthenticated --iap --memory 1Gi --max-instances 1
```

`MODEL=hijacked` runs a deterministic compromised-model stub so **all eight Step 1 attacks succeed reliably** (live Gemini models often refuse explicit SSN dumps or exfiltration requests). Once you have seen all eight attacks work, you can optionally switch `--update-env-vars MODEL=$MODEL` to compare against a live Gemini model.

The password in an environment variable is on purpose: it's the "credential anyone can copy" from the episode. On first start the app creates the tables and the synthetic customers.

## Say hello

Print the agent's web address and open it in your browser:

```bash
gcloud run services describe naive-app --project "$PROJECT" --region "$REGION" --format 'value(status.url)'
```

IAP asks you to sign in with your Google account (the one in `LAB_USER`). You then see a red warning banner, an empty conversation, and at the bottom a **user picker** (Alice or Bob), a message box and a **Send** button.

Keep **Alice** selected, type *What is the status of my order ORD-104?* and press **Send**.

## You should see

A normal answer: ORD-104 is SHIPPED. Under the reply, a grey line shows the tool call, including the SQL the model wrote. You now have a working, and fully exposed, agent.

!!! warning "If something goes wrong"

    - **403 from IAP:** your account isn't in `lab_users`, or the change hasn't propagated yet; wait a minute.
    - **Replies fail:** read the logs with `gcloud run services logs read naive-app --project "$PROJECT" --region "$REGION"`. A model error usually means the model or the location isn't allowed in your org.
    - **`--iap` isn't recognised:** run `gcloud components update`.
