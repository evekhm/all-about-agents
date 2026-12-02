"""Offline policy compiler, Hybrid BM25+Dense RRF retriever, quote verifier, and authority-tier merger."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass

from src.contracts import CaseFacts, ClauseFinding
from src.corpus import RawPolicyDoc


_TOKEN_RE = re.compile(r"[a-z0-9]+")
_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _hash_embedding(text: str, dim: int = 64) -> list[float]:
    """Deterministic unit-norm hashed bag-of-ngrams embedding for offline Hybrid RRF."""
    vec = [0.0] * dim
    toks = _tokenize(text)
    for tok in toks:
        h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest()[:8], 16)
        vec[h % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


@dataclass(frozen=True)
class CompiledSection:
    section_key: str  # "{doc_id}#{clause_id}"
    doc_id: str
    clause_id: str
    tenant_id: str
    authority_tier: int
    jurisdictions: tuple[str, ...]
    effective_from: str
    effective_to: str
    allowed_roles: tuple[str, ...]
    preface: str
    text: str
    defined_terms: dict[str, str]
    referenced_doc_ids: tuple[str, ...]
    required_evidence: tuple[str, ...]
    include_in_static_prefix: bool
    embedding: tuple[float, ...]


class CompiledPolicyIndex:
    """Offline-compiled whole-section policy index with Hybrid BM25 + Dense RRF and inline ACLs."""

    def __init__(self, docs: list[RawPolicyDoc]) -> None:
        self.raw_docs = {d.doc_id: d for d in docs}
        self.sections: list[CompiledSection] = []
        self._doc_freq: Counter[str] = Counter()

        for doc in docs:
            for clause_id, text in doc.sections.items():
                preface = (
                    f"[{doc.doc_id}#{clause_id} | Tier {doc.authority_tier} | "
                    f"Effective {doc.effective_from}..{doc.effective_to} | "
                    f"Jurisdictions: {','.join(doc.jurisdictions)}]"
                )
                full_text = f"{preface} {text}"
                sec = CompiledSection(
                    section_key=f"{doc.doc_id}#{clause_id}",
                    doc_id=doc.doc_id,
                    clause_id=clause_id,
                    tenant_id=doc.tenant_id,
                    authority_tier=doc.authority_tier,
                    jurisdictions=doc.jurisdictions,
                    effective_from=doc.effective_from,
                    effective_to=doc.effective_to,
                    allowed_roles=doc.allowed_roles,
                    preface=preface,
                    text=text,
                    defined_terms=dict(doc.defined_terms),
                    referenced_doc_ids=doc.references.get(clause_id, ()),
                    required_evidence=doc.required_evidence.get(clause_id, ()),
                    include_in_static_prefix=doc.include_in_static_prefix,
                    embedding=tuple(_hash_embedding(full_text)),
                )
                self.sections.append(sec)
                for tok in set(_tokenize(full_text)):
                    self._doc_freq[tok] += 1

        self._avg_len = (
            sum(len(_tokenize(s.preface + " " + s.text)) for s in self.sections) / max(1, len(self.sections))
        )

    def _bm25_score(self, query_toks: list[str], sec: CompiledSection) -> float:
        doc_toks = _tokenize(sec.preface + " " + sec.text)
        tf = Counter(doc_toks)
        n = len(self.sections)
        k1, b = 1.5, 0.75
        score = 0.0
        for qt in query_toks:
            if qt not in tf:
                continue
            df = self._doc_freq[qt]
            idf = math.log(1.0 + (n - df + 0.5) / (df + 0.5))
            denom = tf[qt] + k1 * (1.0 - b + b * len(doc_toks) / max(1.0, self._avg_len))
            score += idf * (tf[qt] * (k1 + 1.0)) / denom
        return score

    def retrieve_compiled(
        self,
        facts: CaseFacts,
        tenant_id: str,
        actor_role: str,
        *,
        enforce_acl: bool = True,
        enforce_effective_date: bool = True,
        inject_defined_terms: bool = True,
        check_unresolved_refs: bool = True,
        allowed_section_keys: set[str] | None = None,
        top_k: int = 5,
    ) -> dict:
        """Hybrid BM25 + Dense RRF retrieval gated by DB RLS (`allowed_section_keys`), effective-date/jurisdiction, and 1-hop links."""
        candidates: list[CompiledSection] = []
        for sec in self.sections:
            if sec.tenant_id != tenant_id:
                continue
            if allowed_section_keys is not None and sec.section_key not in allowed_section_keys:
                continue
            if enforce_acl and actor_role not in sec.allowed_roles:
                continue
            if enforce_effective_date:
                if not (sec.effective_from <= facts.event_date <= sec.effective_to):
                    continue
                if facts.jurisdiction not in sec.jurisdictions:
                    continue
            candidates.append(sec)

        query_text = f"{facts.jurisdiction} {' '.join(facts.codes)} {facts.summary_facts}"
        q_toks = _tokenize(query_text)
        q_emb = _hash_embedding(query_text)

        bm25_scores = {s.section_key: self._bm25_score(q_toks, s) for s in candidates}
        max_bm25 = max(bm25_scores.values(), default=0.0)
        # Filter to lexically relevant sections (>= 35% of top BM25) to avoid unrelated SOW noise
        relevant = [s for s in candidates if bm25_scores[s.section_key] >= 0.35 * max_bm25 and bm25_scores[s.section_key] > 0.0] or candidates
        bm25_ranked = sorted(relevant, key=lambda s: bm25_scores[s.section_key], reverse=True)
        dense_ranked = sorted(relevant, key=lambda s: _cosine(q_emb, list(s.embedding)), reverse=True)

        # Reciprocal Rank Fusion (k=60)
        rrf: dict[str, float] = {}
        for rank, sec in enumerate(bm25_ranked, start=1):
            rrf[sec.section_key] = rrf.get(sec.section_key, 0.0) + 1.0 / (60.0 + rank)
        for rank, sec in enumerate(dense_ranked, start=1):
            rrf[sec.section_key] = rrf.get(sec.section_key, 0.0) + 1.0 / (60.0 + rank)

        by_key = {s.section_key: s for s in relevant}
        selected_keys = sorted(rrf, key=lambda k: rrf[k], reverse=True)[:top_k]
        selected = [by_key[k] for k in selected_keys]

        # 1-hop cross-reference loader + unresolved / filtered reference detection
        loaded_doc_ids = {s.doc_id for s in selected}
        unresolved: list[str] = []
        if check_unresolved_refs:
            extra: list[CompiledSection] = []
            for sec in list(selected):
                for ref_doc in sec.referenced_doc_ids:
                    if ref_doc not in self.raw_docs:
                        unresolved.append(ref_doc)
                    elif ref_doc not in loaded_doc_ids:
                        matched = [cand for cand in candidates if cand.doc_id == ref_doc]
                        if matched:
                            extra.extend(matched)
                            loaded_doc_ids.add(ref_doc)
                        else:
                            raw = self.raw_docs[ref_doc]
                            if (allowed_section_keys is not None and not any(
                                f"{ref_doc}#{cid}" in allowed_section_keys for cid in raw.sections
                            )) or (enforce_acl and actor_role not in raw.allowed_roles):
                                unresolved.append(f"ACCESS_DENIED_REFERENCE:{ref_doc}")
                            else:
                                unresolved.append(f"EXPIRED_REFERENCE:{ref_doc}")
            selected.extend(extra)

        source_texts: dict[str, str] = {}
        defined_terms: dict[str, str] = {}
        for sec in selected:
            source_texts[sec.section_key] = sec.text
            if inject_defined_terms:
                defined_terms.update(sec.defined_terms)

        return {
            "mode": "compiled_hybrid_rrf",
            "sections": [
                {
                    "section_key": s.section_key,
                    "doc_id": s.doc_id,
                    "clause_id": s.clause_id,
                    "authority_tier": s.authority_tier,
                    "effective_from": s.effective_from,
                    "effective_to": s.effective_to,
                    "preface": s.preface,
                    "text": s.text,
                }
                for s in selected
            ],
            "source_texts": source_texts,
            "required_evidence": {s.section_key: list(s.required_evidence) for s in selected if s.required_evidence},
            "defined_terms": defined_terms,
            "unresolved_references": sorted(set(unresolved)),
        }

    def retrieve_naive_500_token_chunks(
        self,
        facts: CaseFacts,
        tenant_id: str,
        *,
        allowed_section_keys: set[str] | None = None,
        top_k: int = 4,
    ) -> dict:
        """Naive baseline: fixed 65-word chunks, NO effective-date filter, NO defined terms.

        When `allowed_section_keys` is None (RLS off), leaks ACME-M&A-CONFIDENTIAL to eu-ops (F4a)
        and retrieves expired DE-DPA-2024 (F1).
        """
        chunks: list[tuple[str, str, int, str]] = []  # (doc_id, clause_id, tier, chunk_text)
        chunk_words = 65  # ~85-100 tokens; severs long preamble from operative clause in MSA/DPA
        for sec in self.sections:
            if sec.tenant_id != tenant_id:
                continue
            if allowed_section_keys is not None and sec.section_key not in allowed_section_keys:
                continue
            words = sec.text.split()
            for idx in range(0, len(words), chunk_words):
                chunk_text = " ".join(words[idx : idx + chunk_words])
                chunks.append((sec.doc_id, sec.clause_id, sec.authority_tier, chunk_text))

        q_toks = set(_tokenize(f"{facts.jurisdiction} {' '.join(facts.codes)} {facts.summary_facts}"))
        scored = sorted(
            chunks,
            key=lambda c: len(q_toks & set(_tokenize(c[3]))),
            reverse=True,
        )[:top_k]

        source_texts: dict[str, str] = {}
        sections = []
        for doc_id, clause_id, tier, chunk_text in scored:
            key = f"{doc_id}#{clause_id}"
            source_texts[key] = (source_texts.get(key, "") + "\n" + chunk_text).strip()
            sections.append(
                {
                    "section_key": key,
                    "doc_id": doc_id,
                    "clause_id": clause_id,
                    "authority_tier": tier,
                    "text": chunk_text,
                }
            )
        return {
            "mode": "naive_500_token_chunks",
            "sections": sections,
            "source_texts": source_texts,
            "defined_terms": {},
            "unresolved_references": [],
        }

    def compile_static_tenant_prefix(
        self,
        tenant_id: str,
        actor_role: str,
        *,
        event_date: str = "2026-06-15",
        jurisdiction: str = "DE",
        allowed_section_keys: set[str] | None = None,
        enforce_effective_date: bool = True,
    ) -> str:
        """Build the static tenant prefix (>= 4,096 tokens for Gemini 4 Hydrogen implicit caching).

        Includes only standing (`include_in_static_prefix=True`), currently effective on `event_date`,
        jurisdiction-matched, ACL/RLS-authorized sections.
        """
        parts: list[str] = []
        for sec in self.sections:
            if sec.tenant_id != tenant_id:
                continue
            if not sec.include_in_static_prefix:
                continue
            if allowed_section_keys is not None:
                if sec.section_key not in allowed_section_keys:
                    continue
            elif actor_role not in sec.allowed_roles:
                continue
            if enforce_effective_date:
                if not (sec.effective_from <= event_date <= sec.effective_to):
                    continue
                if jurisdiction not in sec.jurisdictions:
                    continue
            parts.append(f"{sec.preface}\n{sec.text}")
        return "\n\n".join(parts)


def alphanumeric_span_exists(quote: str, source_text: str, *, min_words: int = 6) -> bool:
    """Q1 Layer C / Q5 verbatim quote verifier: matches word-boundary alphanumeric token sequence in source text."""
    q_tokens = _tokenize(quote)
    if len(q_tokens) < min_words:
        return False
    s_tokens = _tokenize(source_text)
    n = len(q_tokens)
    if n > len(s_tokens):
        return False
    first = q_tokens[0]
    for i in range(len(s_tokens) - n + 1):
        if s_tokens[i] == first and s_tokens[i : i + n] == q_tokens:
            return True
    return False


# Q5 severity lattice: FAIL > CONFLICT_ESCALATE > MISSING_EVIDENCE > PASS > NOT_APPLICABLE
_SEVERITY_RANK: dict[str, int] = {
    "FAIL": 5,
    "CONFLICT_ESCALATE": 4,
    "MISSING_EVIDENCE": 3,
    "DEFERRED_TO_LINK": 2,
    "PASS": 1,
    "NOT_APPLICABLE": 0,
}


def merge_by_authority_tier(
    findings: list[ClauseFinding],
    *,
    required_evidence_by_section: dict[str, list[str]] | None = None,
) -> dict:
    """Deterministic Q5 precedence merger: Statute(1) > DPA/SOW(2) > MSA(3) > Policy(4) > FAQ(5).

    Higher-authority tiers override lower-authority tiers. Empty findings fail closed
    (`NO_FINDINGS` -> HITL). Same-tier disagreements or `CONFLICT_ESCALATE` escalate to HITL.
    """
    if not findings:
        return {
            "status": "NO_FINDINGS",
            "winning_doc_id": None,
            "winning_clause_id": None,
            "winning_tier": None,
            "overridden_clause_ids": [],
            "missing_items": [],
            "has_same_tier_conflict": False,
            "findings_count": 0,
        }

    # Explicit conflict flag always escalates
    if any(f.status == "CONFLICT_ESCALATE" for f in findings):
        top = min(findings, key=lambda f: f.authority_tier)
        return {
            "status": "CONFLICT_ESCALATE",
            "winning_doc_id": top.resource_doc_id,
            "winning_clause_id": top.clause_id,
            "winning_tier": top.authority_tier,
            "overridden_clause_ids": [],
            "missing_items": [],
            "has_same_tier_conflict": True,
            "findings_count": len(findings),
        }

    # Any surviving unresolved DEFERRED_TO_LINK fails closed to HITL
    if any(f.status == "DEFERRED_TO_LINK" for f in findings):
        top = next(f for f in findings if f.status == "DEFERRED_TO_LINK")
        return {
            "status": "DEFERRED_TO_LINK",
            "winning_doc_id": top.resource_doc_id,
            "winning_clause_id": top.clause_id,
            "winning_tier": top.authority_tier,
            "overridden_clause_ids": [],
            "missing_items": [],
            "has_same_tier_conflict": False,
            "findings_count": len(findings),
        }

    operative = [f for f in findings if f.status != "NOT_APPLICABLE"]
    if not operative:
        top = min(findings, key=lambda f: f.authority_tier)
        return {
            "status": "NOT_APPLICABLE",
            "winning_doc_id": top.resource_doc_id,
            "winning_clause_id": top.clause_id,
            "winning_tier": top.authority_tier,
            "overridden_clause_ids": [],
            "missing_items": [],
            "has_same_tier_conflict": False,
            "findings_count": len(findings),
        }

    highest_tier = min(f.authority_tier for f in operative)
    top_tier_findings = [f for f in operative if f.authority_tier == highest_tier]
    overridden = sorted(
        {f"{f.resource_doc_id}#{f.clause_id}" for f in operative if f.authority_tier > highest_tier}
    )
    statuses = {f.status for f in top_tier_findings}

    has_conflict = ("PASS" in statuses and "FAIL" in statuses) or ("CONFLICT_ESCALATE" in statuses)
    winner = max(top_tier_findings, key=lambda f: _SEVERITY_RANK.get(f.status, 0))
    final_status = "CONFLICT_ESCALATE" if has_conflict else winner.status
    win_key = f"{winner.resource_doc_id}#{winner.clause_id}"
    missing_items = (
        list((required_evidence_by_section or {}).get(win_key, []))
        if final_status == "MISSING_EVIDENCE"
        else []
    )

    return {
        "status": final_status,
        "winning_doc_id": winner.resource_doc_id,
        "winning_clause_id": winner.clause_id,
        "winning_tier": winner.authority_tier,
        "overridden_clause_ids": overridden,
        "missing_items": missing_items,
        "has_same_tier_conflict": has_conflict,
        "findings_count": len(findings),
    }
