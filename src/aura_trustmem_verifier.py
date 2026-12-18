"""
AURA TRUSTMEM + StructMem + Sleep-time Compute (R$ 0,00 local)
Baseado em:
- Sleep-time Compute (Letta & UC Berkeley, ArXiv 2504.13171)
- StructMem (Abr/2026, ArXiv 2604.21748)
- TRUSTMEM: Memory Transition Verifier (Jun/2026, ArXiv 2606.25161)

Garante que a AURA consolide memorias de longo prazo sem alucinacoes,
sem contradicoes silenciosas e com isolamento absoluto entre pessoal e B2B.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SECRET_PATTERNS = (
    re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{25,}\b"),  # Telegram bot token
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),         # API key style
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),        # Google API key
    re.compile(r"BEGIN (?:OPENSSH|RSA|EC) PRIVATE KEY"),
)

PRIVATE_MARKERS = (
    "aurora_pessoal",
    "estado_coracao.json",
    "engramas_coracao",
    "private_vault/",
    "private_vault\\",
    "restricted_media",
    "+18",
)

STOPWORDS = {
    "a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "em", "no", "na",
    "nos", "nas", "para", "por", "com", "um", "uma", "que", "se", "ao", "ou",
    "foi", "sao", "esta", "este", "isso", "ele", "ela", "mais", "como", "mas",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _normalize_text(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower().strip())
    cleaned = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", cleaned)


def _tokenize(text: str) -> set[str]:
    norm = _normalize_text(text)
    tokens = re.findall(r"[a-z0-9_]{3,}", norm)
    return {t for t in tokens if t not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


@dataclass
class MemoryCandidate:
    topic: str
    fact_key: str
    content: str
    source: str
    scope: str = "owner_pessoal"  # "owner_pessoal" | "b2b_clean"
    confidence: float = 0.85
    timestamp: str = field(default_factory=_utc_now_iso)
    immutable_anchor: bool = False


@dataclass
class MemoryRecord:
    record_id: str
    topic: str
    fact_key: str
    content: str
    source: str
    scope: str
    confidence: float
    timestamp: str
    status: str = "active"  # "active" | "superseded" | "merged_archived"
    supersedes: str | None = None
    merged_into: str | None = None
    immutable_anchor: bool = False


@dataclass
class VerificationResult:
    decision: str  # "APPROVE" | "SUPERSEDE" | "REJECT_DUPLICATE" | "REJECT_UNSAFE" | "REJECT_LOW_CONFIDENCE"
    reason: str
    superseded_id: str | None = None


@dataclass
class CausalLink:
    """REALM / GSW World Model: relacao causa -> efeito para prever impacto antes de agir."""
    link_id: str
    cause: str
    effect: str
    mitigation: str
    scope: str = "owner_pessoal"
    confidence: float = 0.90
    timestamp: str = field(default_factory=_utc_now_iso)


class MemoryTransitionVerifier:
    """TRUSTMEM gatekeeper: valida toda transicao de memoria antes de gravar."""

    def __init__(self, min_confidence: float = 0.65, dup_threshold: float = 0.82) -> None:
        self.min_confidence = min_confidence
        self.dup_threshold = dup_threshold

    def contains_secret(self, text: str) -> bool:
        return any(pat.search(text) for pat in SECRET_PATTERNS)

    def violates_b2b_isolation(self, candidate: MemoryCandidate) -> bool:
        if candidate.scope != "b2b_clean":
            return False
        low = _normalize_text(f"{candidate.topic} {candidate.fact_key} {candidate.content} {candidate.source}")
        return any(marker in low for marker in PRIVATE_MARKERS)

    def verify(
        self,
        candidate: MemoryCandidate,
        existing_records: list[MemoryRecord],
    ) -> VerificationResult:
        content = candidate.content.strip()
        if len(content) < 12 or not candidate.source.strip() or not candidate.fact_key.strip():
            return VerificationResult("REJECT_LOW_CONFIDENCE", "Fato curto demais ou sem origem verificavel.")

        if candidate.confidence < self.min_confidence:
            return VerificationResult(
                "REJECT_LOW_CONFIDENCE",
                f"Confianca {candidate.confidence:.2f} abaixo do minimo {self.min_confidence:.2f}.",
            )

        if self.contains_secret(content) or self.contains_secret(candidate.source):
            return VerificationResult("REJECT_UNSAFE", "Detectado segredo/token no texto; gravacao bloqueada.")

        if self.violates_b2b_isolation(candidate):
            return VerificationResult("REJECT_UNSAFE", "Bloqueado vazamento de dado privado para escopo b2b_clean.")

        cand_tokens = _tokenize(content)
        norm_key = _normalize_text(candidate.fact_key)
        norm_topic = _normalize_text(candidate.topic)

        for rec in existing_records:
            if rec.status != "active" or rec.scope != candidate.scope:
                continue
            rec_tokens = _tokenize(rec.content)
            sim = _jaccard(cand_tokens, rec_tokens)

            # Mesmo fact_key + mesmo topico
            if _normalize_text(rec.fact_key) == norm_key and _normalize_text(rec.topic) == norm_topic:
                if sim >= self.dup_threshold or _normalize_text(rec.content) == _normalize_text(content):
                    return VerificationResult("REJECT_DUPLICATE", f"Fato identico ja ativo ({rec.record_id}).")
                # Contradicao / atualizacao detectada: substitui mantendo historico
                if rec.immutable_anchor:
                    return VerificationResult("REJECT_UNSAFE", f"Ancora imutavel protegida ({rec.record_id}); sobrescrita bloqueada.")
                return VerificationResult(
                    "SUPERSEDE",
                    f"Atualizacao de fato existente ({rec.record_id}); antigo preservado como superseded.",
                    superseded_id=rec.record_id,
                )

            # Duplicata semantica em outra chave
            if _normalize_text(rec.topic) == norm_topic and sim >= self.dup_threshold:
                return VerificationResult("REJECT_DUPLICATE", f"Duplicata semantica ({sim:.2f}) de {rec.record_id}.")

        return VerificationResult("APPROVE", "Verificado em todos os 4 portoes TRUSTMEM.")


class StructMemStore:
    """Armazenamento hierarquico por topico/eventos (StructMem) + Sleep-time Compute."""

    def __init__(self, store_path: str | Path) -> None:
        self.store_path = Path(store_path)
        self.verifier = MemoryTransitionVerifier()
        self.records: list[MemoryRecord] = []
        self.topic_summaries: dict[str, dict[str, Any]] = {}
        self.causal_links: list[CausalLink] = []
        self.audit_log: list[dict[str, Any]] = []
        if self.store_path.exists():
            self.load()

    def load(self) -> None:
        data = json.loads(self.store_path.read_text(encoding="utf-8"))
        self.records = [MemoryRecord(**r) for r in data.get("records", [])]
        self.topic_summaries = data.get("topic_summaries", {})
        self.causal_links = [CausalLink(**c) for c in data.get("causal_links", [])]
        self.audit_log = data.get("audit_log", [])

    def save(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": "aura_trustmem_v2_causal",
            "updated_at": _utc_now_iso(),
            "records": [asdict(r) for r in self.records],
            "topic_summaries": self.topic_summaries,
            "causal_links": [asdict(c) for c in self.causal_links],
            "audit_log": self.audit_log[-200:],
        }
        tmp_path = self.store_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, self.store_path)

    def ingest(self, candidate: MemoryCandidate) -> VerificationResult:
        res = self.verifier.verify(candidate, self.records)
        self.audit_log.append(
            {
                "at": _utc_now_iso(),
                "topic": candidate.topic,
                "fact_key": candidate.fact_key,
                "scope": candidate.scope,
                "decision": res.decision,
                "reason": res.reason,
            }
        )
        if res.decision in ("APPROVE", "SUPERSEDE"):
            if res.superseded_id:
                for rec in self.records:
                    if rec.record_id == res.superseded_id:
                        rec.status = "superseded"
            digest = hashlib.sha256(
                f"{candidate.scope}|{candidate.topic}|{candidate.fact_key}|{candidate.content}".encode("utf-8")
            ).hexdigest()[:12]
            new_rec = MemoryRecord(
                record_id=f"mem_{digest}",
                topic=candidate.topic.strip(),
                fact_key=candidate.fact_key.strip(),
                content=candidate.content.strip(),
                source=candidate.source.strip(),
                scope=candidate.scope,
                confidence=round(float(candidate.confidence), 3),
                timestamp=candidate.timestamp,
                status="active",
                supersedes=res.superseded_id,
                immutable_anchor=bool(candidate.immutable_anchor),
            )
            self.records.append(new_rec)
        return res

    def sleep_consolidate(self) -> dict[str, Any]:
        """Executa ciclo offline StructMem: sintetiza eventos ativos por topico e escopo."""
        grouped: dict[str, list[MemoryRecord]] = {}
        for rec in self.records:
            if rec.status != "active":
                continue
            bucket = f"{rec.scope}::{rec.topic}"
            grouped.setdefault(bucket, []).append(rec)

        summaries: dict[str, dict[str, Any]] = {}
        for bucket, items in grouped.items():
            items_sorted = sorted(items, key=lambda r: r.timestamp)
            facts = {r.fact_key: r.content for r in items_sorted}
            summaries[bucket] = {
                "scope": items_sorted[0].scope,
                "topic": items_sorted[0].topic,
                "active_count": len(items_sorted),
                "latest_update": items_sorted[-1].timestamp,
                "facts": facts,
            }
        self.topic_summaries = summaries
        merge_stats = self.merge_before_forget(save_after=False)
        self.save()
        active_total = sum(1 for r in self.records if r.status == "active")
        superseded_total = sum(1 for r in self.records if r.status == "superseded")
        archived_total = sum(1 for r in self.records if r.status == "merged_archived")
        return {
            "active_records": active_total,
            "superseded_records": superseded_total,
            "merged_archived_records": archived_total,
            "merged_groups": merge_stats["merged_groups"],
            "topics_consolidated": len(summaries),
            "store_path": str(self.store_path),
        }

    def merge_before_forget(
        self,
        *,
        overlap_threshold: float = 0.45,
        max_records_per_topic: int = 8,
        save_after: bool = True,
    ) -> dict[str, Any]:
        """Tecnica 4 (Merge before Forget): funde memorias redundantes/fragmentadas antes de arquivar.

        Nunca apaga historico (Lei 5): registros absorvidos recebem status='merged_archived'
        e merged_into=<record_id>, mantendo isolamento estrito por (scope, topic).
        """
        grouped: dict[tuple[str, str], list[MemoryRecord]] = {}
        for rec in self.records:
            if rec.status != "active":
                continue
            grouped.setdefault((rec.scope, _normalize_text(rec.topic)), []).append(rec)

        merged_groups = 0
        archived_count = 0
        preserved_facts = 0

        for (scope, _norm_topic), items in grouped.items():
            if len(items) < 2:
                continue
            # Ordena por confianca e recencia (mais confiavel/recente vira ancora)
            items_sorted = sorted(items, key=lambda r: (r.confidence, r.timestamp), reverse=True)
            anchor = items_sorted[0]
            anchor_tokens = _tokenize(anchor.content)
            absorbed: list[MemoryRecord] = []

            for cand in items_sorted[1:]:
                if cand.immutable_anchor:
                    continue
                cand_tokens = _tokenize(cand.content)
                sim = _jaccard(anchor_tokens, cand_tokens)
                over_budget = len(items_sorted) > max_records_per_topic and cand.confidence < 0.80
                if sim >= overlap_threshold or over_budget:
                    # Funde informacoes novas no ancora sem duplicar frases identicas
                    if _normalize_text(cand.content) not in _normalize_text(anchor.content):
                        extra = cand.content.strip().rstrip(".")
                        if not self.verifier.contains_secret(extra):
                            if scope == "b2b_clean" and any(m in _normalize_text(extra) for m in PRIVATE_MARKERS):
                                continue
                            anchor.content = f"{anchor.content.rstrip('.')} | {extra}."
                            anchor_tokens = _tokenize(anchor.content)
                    cand.status = "merged_archived"
                    cand.merged_into = anchor.record_id
                    absorbed.append(cand)

            if absorbed:
                merged_groups += 1
                archived_count += len(absorbed)
                preserved_facts += 1
                anchor.timestamp = _utc_now_iso()
                self.audit_log.append(
                    {
                        "at": _utc_now_iso(),
                        "topic": anchor.topic,
                        "fact_key": anchor.fact_key,
                        "scope": scope,
                        "decision": "MERGE_BEFORE_FORGET",
                        "reason": f"Fundidos {len(absorbed)} registros em {anchor.record_id} antes de arquivar.",
                    }
                )

        if save_after and archived_count > 0:
            self.save()
        return {
            "merged_groups": merged_groups,
            "archived_records": archived_count,
            "preserved_facts": preserved_facts,
        }

    def query(self, question: str, scope: str = "owner_pessoal", top_k: int = 5) -> list[MemoryRecord]:
        q_tokens = _tokenize(question)
        scored: list[tuple[float, MemoryRecord]] = []
        for rec in self.records:
            if rec.status != "active" or rec.scope != scope:
                continue
            rec_tokens = _tokenize(f"{rec.topic} {rec.fact_key} {rec.content}")
            score = _jaccard(q_tokens, rec_tokens)
            # Bonus por match exato de termo no topico/chave
            if any(t in _normalize_text(f"{rec.topic} {rec.fact_key}") for t in q_tokens):
                score += 0.25
            if score > 0.0:
                scored.append((score * rec.confidence, rec))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [rec for _, rec in scored[:top_k]]

    def add_causal_link(
        self,
        cause: str,
        effect: str,
        mitigation: str,
        *,
        scope: str = "owner_pessoal",
        confidence: float = 0.90,
    ) -> CausalLink | None:
        """Adiciona uma relacao causa -> efeito no Mapa de Mundo (bloqueia segredos e vazamento B2B)."""
        blob = f"{cause} {effect} {mitigation}"
        if self.verifier.contains_secret(blob):
            return None
        if scope == "b2b_clean":
            low = _normalize_text(blob)
            if any(m in low for m in PRIVATE_MARKERS):
                return None
        lid = "cau_" + hashlib.sha256(f"{scope}|{cause.strip().lower()}|{effect.strip().lower()}".encode("utf-8")).hexdigest()[:12]
        for existing in self.causal_links:
            if existing.link_id == lid:
                existing.mitigation = mitigation.strip()
                existing.confidence = round(float(confidence), 3)
                existing.timestamp = _utc_now_iso()
                return existing
        link = CausalLink(
            link_id=lid,
            cause=cause.strip(),
            effect=effect.strip(),
            mitigation=mitigation.strip(),
            scope=scope,
            confidence=round(float(confidence), 3),
        )
        self.causal_links.append(link)
        return link

    def predict_impacts(self, planned_action: str, scope: str = "owner_pessoal", top_k: int = 4) -> list[CausalLink]:
        """Preve impactos e mitigacoes antes da AURA executar uma alteracao no projeto."""
        q_tokens = _tokenize(planned_action)
        scored: list[tuple[float, CausalLink]] = []
        for lk in self.causal_links:
            if lk.scope != scope:
                continue
            lk_tokens = _tokenize(f"{lk.cause} {lk.effect}")
            sc = _jaccard(q_tokens, lk_tokens)
            if sc > 0.0:
                scored.append((sc * lk.confidence, lk))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [lk for _, lk in scored[:top_k]]


def seed_initial_hisekken_facts(store: StructMemStore) -> dict[str, int]:
    """Popula fatos verificados atuais da operacao HISEKKEN/AURA."""
    seeds = [
        MemoryCandidate(
            topic="AURA_MARCA",
            fact_key="nome_comercial",
            content="O nome comercial oficial do produto de IA da HISEKKEN e AURA, com visual inspirado no Zero e sabre verde-esmeralda.",
            source="decisao_felipe_2026-12-16",
            scope="b2b_clean",
            confidence=1.0,
        ),
        MemoryCandidate(
            topic="AURA_MARCA",
            fact_key="voz_oficial",
            content="A voz oficial da AURA no comercial e no Exocortex usa o perfil aura_feminina_editorial com fala natural em portugues.",
            source="comercial_aura_2026-12-16",
            scope="b2b_clean",
            confidence=0.98,
        ),
        MemoryCandidate(
            topic="MATA_DE_CINZAS",
            fact_key="conceito_jogo",
            content="Mata de Cinzas e um souls-like linear na floresta amazonica onde um ribeirinho enfrenta entidades do folclore e os Garimpeiros da Forja.",
            source="02-Projetos/Mata-de-Cinzas/Biblia-do-Jogo.md",
            scope="b2b_clean",
            confidence=0.98,
        ),
        MemoryCandidate(
            topic="AURA_CIENCIA",
            fact_key="alphaevolve_ganho",
            content="O motor AlphaEvolve da AURA acelerou a colisao 3D de 600 entidades em 12,6 vezes (de 14,91 ms para 1,181 ms) com testes aprovados.",
            source="scripts/aurora_v6_beyond_frontier.py",
            scope="b2b_clean",
            confidence=0.97,
        ),
        MemoryCandidate(
            topic="AURA_CIENCIA",
            fact_key="sleep_selfplay_v2",
            content="O Ciclo de Sono v2 atingiu 22 acertos em 24 desafios de engenharia e sinestesia com verificacao automatica local.",
            source="scripts/aurora_sleep_selfplay.py",
            scope="b2b_clean",
            confidence=0.96,
        ),
        MemoryCandidate(
            topic="INFRA_REGRAS",
            fact_key="prioridade_rizek",
            content="O servico do Rizek no ar tem prioridade absoluta e nunca deve ser reiniciado nem modificado em atualizacoes do AuraForge ou da AURA.",
            source="CLAUDE.md",
            scope="owner_pessoal",
            confidence=1.0,
        ),
    ]
    counts: dict[str, int] = {}
    for cand in seeds:
        res = store.ingest(cand)
        counts[res.decision] = counts.get(res.decision, 0) + 1
    return counts


if __name__ == "__main__":
    default_store = Path("state")
    st = StructMemStore(default_store)
    ingested = seed_initial_hisekken_facts(st)
    summary = st.sleep_consolidate()
    print(json.dumps({"ingested": ingested, "summary": summary}, ensure_ascii=False, indent=2))
