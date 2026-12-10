# All About Agents

Architecture notes, field guides, and reference blueprints on building and operating production AI systems.

## Read Online

- **Series home:** <https://evekhm.github.io/all-about-agents/>
- **Episode 01 — Securing the Agent-to-Database Connection:** [web page](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html) · [PDF](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.pdf) · [Medium](https://medium.com/google-cloud/securing-ai-agents-threats-defenses-and-post-quantum-readiness-9be7202e1efc)
- **Episode 02 — A Mental Model for Designing Agentic Systems:** [web page](https://evekhm.github.io/all-about-agents/ep02_designing_agentic_systems.html) · [PDF](https://evekhm.github.io/all-about-agents/ep02_designing_agentic_systems.pdf) · [Medium](https://medium.com/google-cloud/a-mental-model-for-designing-agentic-systems-aaf90dcc9f3d)
- **Episode 03 — AI System Design Interview Questions:** [Question 01 · Trust](https://evekhm.github.io/all-about-agents/ep03_q1_enterprise_llm_trust.html) · [Question 02 · Model Spectrum](https://evekhm.github.io/all-about-agents/ep03_q2_model_spectrum_economics.html) · [Question 03 · Forecasting](https://evekhm.github.io/all-about-agents/ep03_q3_retail_demand_forecasting.html) · [Question 04 · Context & RAG](https://evekhm.github.io/all-about-agents/ep03_q4_modern_rag_pairings.html) · [Question 05 · Domain Agent](https://evekhm.github.io/all-about-agents/ep03_q5_domain_specific_agent.html) · [Question 06 · GPU Serving](https://evekhm.github.io/all-about-agents/ep03_q6_llm_gpu_serving_mechanics.html)
## Topic: Agentic Governance

### [Episode 01 — Securing the Agent-to-Database Connection](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html) ([PDF](ep01_securing_agent_to_database.pdf) · [Medium](https://medium.com/google-cloud/securing-ai-agents-threats-defenses-and-post-quantum-readiness-9be7202e1efc))

Follows a customer request from the top-level picture (user, agent, and database) down to the low-level details of each hop: which token travels on each call, which SQL runs, and whose identity the database sees. Maps where threats strike on the wire and layers defense-in-depth guardrails aligned to the OWASP Agentic Top 10 (2026) and OWASP LLM Top 10 (2025). The resulting architecture brings together workload identity, gateways, engine-level access rules, private networking, human approval, and audit on Google Cloud.

- **Hands-on lab:** [ep01_securing_agent_to_database-lab/](ep01_securing_agent_to_database-lab/README.md) · [Start Here Guide](ep01_securing_agent_to_database-lab/docs/START_HERE.md) · [Progress](ep01_securing_agent_to_database-lab/PROGRESS.md)

## Topic: System Design

### [Episode 02 — A Mental Model for Designing Agentic Systems](https://evekhm.github.io/all-about-agents/ep02_designing_agentic_systems.html) ([PDF](ep02_designing_agentic_systems.pdf) · [Medium](https://medium.com/google-cloud/a-mental-model-for-designing-agentic-systems-aaf90dcc9f3d))

Starts from an abstract sequence of agents and follows it down to what that sketch actually means as an architecture: where language models belong versus deterministic code, how the surrounding harness coordinates control flow and state, and how structured context moves from one step to the next. Uses a self-healing code repository system as a reference example to lay out a systematic, reusable approach to agentic system design. Ends with that architecture mapped onto Google Cloud, a printable cheat sheet, and a bridge into the controls of Episode 01.

## Topic: AI System Design Interviews

### Episode 03 — AI System Design Interview Questions

Six standalone deep dives covering core questions companies test in AI system-design interviews:

- **[Question 01 — Making an LLM Trustworthy for an Enterprise Customer](https://evekhm.github.io/all-about-agents/ep03_q1_enterprise_llm_trust.html)** ([PDF](ep03_q1_enterprise_llm_trust.pdf))
  - *“We can’t put a model in front of our customers or regulators if it’s a black box.” How far can anyone see into why a model gave an answer, and how do you design the system so the customer can still trust and audit it?*
  - **Answer in brief.** No one can prove why a model gave a specific answer, so trust comes from the system around it. “Black box” covers nine customer concerns (explainability, data governance, accountability, version stability, and five more); those concerns, regulation, and error cost decide which controls come first:
    - **Ground every claim in a source.** Customer data stays inside a perimeter, and every claim is checked against the customer document it cites.
    - **Put rules and decisions in code.** Code checks quotes, rules, and thresholds; for high-stakes cases the model reads, code decides, and a qualified human owns every denial.
    - **Route by risk and record every step.** Uncertain or high-impact cases go to a named reviewer on checkable evidence, and every decision can be replayed.
    - **Gate every change.** An expert-built golden set, pinned model versions, and shadow-mode rollout behind a kill switch.
- **[Question 02 — Open-Weight vs. Proprietary Models Across the Full Model Spectrum](https://evekhm.github.io/all-about-agents/ep03_q2_model_spectrum_economics.html)** ([PDF](ep03_q2_model_spectrum_economics.pdf))
  - *Should a customer self-host an open-weight model or use a proprietary API, and does every task even need a large language model?*
  - **Answer in brief.** Narrow the options through three sequential gates:
    - **Hard constraints first.** Rule out illegal or physically impossible options (latency, data residency, frozen-weight audits, team skills) before any benchmark.
    - **Serving physics and cost second.** Check that weights and KV cache fit in GPU memory, and whether traffic keeps dedicated GPUs busy enough to beat a pay-per-token API.
    - **Empirical quality third.** Test on the customer’s own golden set and pick the lowest cost per resolved task. Most production systems combine two or three model tiers behind a router.
- **[Question 03 — Production Retail Demand Forecasting and Honest LLM Scoping](https://evekhm.github.io/all-about-agents/ep03_q3_retail_demand_forecasting.html)** ([PDF](ep03_q3_retail_demand_forecasting.pdf))
  - *“Can we use an LLM to forecast store-level demand for every product?”*
  - **Answer in brief.** Keep text LLMs off raw numerical time-series prediction:
    - **Uncensor demand history first.** Separate stockout zeros from true zero-demand days.
    - **Forecast with specialized numerical models.** Gradient-boosted trees, time-series foundation models, and count models, each matched to a kind of SKU.
    - **Scope LLMs to backtest-gated sidecars.** Feature extraction from text, human-approved shock alerts, and a copilot that explains forecasts to merchandisers.
- **[Question 04 — Retrieval and Context Engineering in the Long-Context Era](https://evekhm.github.io/all-about-agents/ep03_q4_modern_rag_pairings.html)** ([PDF](ep03_q4_modern_rag_pairings.pdf))
  - *As context windows reach a million tokens, is retrieval still necessary? And how should the context of a multi-step system be selected, ordered, and maintained?*
  - **Answer in brief.** Retrieval stays necessary: enterprise data outgrows any window and needs access filtering, every uncached token adds cost and latency, and accuracy drops as input grows. Context engineering then decides what the model reads:
    - **Selection.** Hybrid search with reranking, SQL for totals, graphs for relationships, a cached prompt for small static corpora.
    - **Ordering.** Stable content first for the prompt cache, strongest evidence at the edges, the question last.
    - **Maintenance.** Clear used tool outputs, compact long histories, explore in sub-agents.
    - **Verification.** Grounding checks, declining on weak evidence, and evals that separate retrieval failures from generation failures.
- **[Question 05 — Building a Lean, Domain-Specific Agent](https://evekhm.github.io/all-about-agents/ep03_q5_domain_specific_agent.html)** ([PDF](ep03_q5_domain_specific_agent.pdf) · [Capstone Lab (WIP)](ep03_domain_agent_capstone-lab/))
  - *How do you build a reliable agent over contracts or policies with custom terminology, rules that refer to other rules, and conflicting provisions, while keeping it to one lean agent?*
  - **Answer in brief.** Keep one LLM agent inside a deterministic workflow and move structure, terminology, and precedence into code:
    - **Compile contracts offline.** Intact sections, cross-reference links, and a glossary of defined terms.
    - **Inject ground truth at runtime.** Defined terms and database facts go in before the model reasons, and every status requires a verbatim quote.
    - **Resolve precedence in code and escalate edge cases.** Hierarchy overrides run in code; equal-tier contradictions and unverified quotes go to a human.
- **[Question 06 — Paying for a GPU That Mostly Waits](https://evekhm.github.io/all-about-agents/ep03_q6_llm_gpu_serving_mechanics.html)** ([PDF](ep03_q6_llm_gpu_serving_mechanics.pdf))
  - *Why does generating an output token cost several times more than reading an input token when the math per token is the same, and why does prompt caching cut that cost so sharply?*
  - **Answer in brief.** Cost follows how bytes move across the GPU memory hierarchy:
    - **Memory bandwidth is the bottleneck.** Compute happens in tiny on-chip memory, so moving weights out of HBM sets serving speed.
    - **Input is limited by compute; output by memory bandwidth.** Prefill reads the weights once for the whole prompt; decode rereads the weights and each user’s KV cache for every token.
    - **Precision and batching cut GPU time per token.** Fewer bits per weight move fewer bytes per step, and batching shares each weight read across concurrent users.
    - **Prompt caching swaps recomputation for a memory read.** Reusing a saved prefix costs a small fraction of recomputing it.
