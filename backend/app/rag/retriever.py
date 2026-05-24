"""Retrieval híbrido — coseno TF-IDF + BM25 + RRF (Reciprocal Rank Fusion).

Implementado sin dependencias de embeddings externos para que SAGA pueda correr
out-of-the-box. La interfaz queda lista para swap a Qdrant + Cohere Rerank
(sección 9.2 del documento de requerimientos).
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from ..config import settings
from .caribbean import expand_query, normalize_caribbean
from .ingest import KnowledgeChunk, load_knowledge_chunks


SPANISH_STOPWORDS = {
    "de", "la", "que", "el", "en", "y", "a", "los", "se", "del",
    "las", "por", "un", "para", "con", "no", "una", "su", "al",
    "lo", "como", "más", "mas", "pero", "sus", "le", "ya", "o",
    "este", "sí", "porque", "esta", "entre", "cuando", "muy", "sin",
    "sobre", "también", "tambien", "me", "hasta", "hay", "donde",
    "quien", "desde", "todo", "nos", "durante", "todos", "uno",
    "les", "ni", "contra", "otros", "ese", "eso", "ante", "ellos",
    "e", "esto", "mí", "antes", "algunos", "qué", "que", "unos",
    "yo", "otro", "otras", "otra", "él", "tanto", "esa", "estos",
    "mucho", "quienes", "nada", "muchos", "cual", "poco", "ella",
    "estar", "estas", "algunas", "algo", "nosotros", "mi", "mis",
    "tú", "te", "ti", "tu", "tus", "ellas", "nosotras", "vosotros",
    "vosotras", "os", "mío", "mía", "míos", "mías", "tuyo", "tuya",
    "tuyos", "tuyas", "suyo", "suya", "suyos", "suyas", "nuestro",
    "nuestra", "nuestros", "nuestras", "vuestro", "vuestra", "vuestros",
    "vuestras", "esos", "esas", "puede", "es", "son", "fue", "ser",
    "han", "ha", "he",
}


def _strip(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _tokenize(text: str) -> list[str]:
    text = _strip(text.lower())
    tokens = re.findall(r"[a-z0-9%]+", text)
    return [t for t in tokens if len(t) > 1 and t not in SPANISH_STOPWORDS]


@dataclass
class RetrievedChunk:
    chunk: KnowledgeChunk
    score: float
    score_vector: float
    score_bm25: float
    rank_final: int


class HybridRetriever:
    """Índice en memoria construido al startup. Sustituible por Qdrant en producción."""

    def __init__(self) -> None:
        self.chunks: list[KnowledgeChunk] = []
        self._tokens: list[list[str]] = []
        self._tf: list[Counter] = []
        self._df: Counter = Counter()
        self._avgdl: float = 1.0
        self._N: int = 0
        self._idf: dict[str, float] = {}

    def build(self) -> None:
        self.chunks = load_knowledge_chunks()
        self._N = len(self.chunks)
        self._tokens = [_tokenize(c.contenido + " " + (c.seccion or "")) for c in self.chunks]
        self._tf = [Counter(toks) for toks in self._tokens]
        self._df = Counter()
        for toks in self._tokens:
            for t in set(toks):
                self._df[t] += 1
        self._avgdl = (sum(len(t) for t in self._tokens) / max(self._N, 1)) or 1.0
        # idf clásico (smooth)
        self._idf = {t: math.log((self._N - df + 0.5) / (df + 0.5) + 1.0) for t, df in self._df.items()}

    def _bm25(self, query_tokens: list[str], idx: int, k1: float = 1.5, b: float = 0.75) -> float:
        tf = self._tf[idx]
        dl = len(self._tokens[idx]) or 1
        score = 0.0
        for q in query_tokens:
            if q not in tf:
                continue
            f = tf[q]
            idf = self._idf.get(q, 0.0)
            denom = f + k1 * (1 - b + b * dl / self._avgdl)
            score += idf * (f * (k1 + 1)) / max(denom, 1e-9)
        return score

    def _cosine_tfidf(self, query_tokens: list[str], idx: int) -> float:
        if not query_tokens:
            return 0.0
        # vector de query con TF-IDF
        q_tf = Counter(query_tokens)
        q_vec = {t: q_tf[t] * self._idf.get(t, 0.0) for t in q_tf}
        d_tf = self._tf[idx]
        d_vec = {t: d_tf[t] * self._idf.get(t, 0.0) for t in d_tf}
        num = sum(q_vec.get(t, 0.0) * d_vec.get(t, 0.0) for t in q_vec)
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        d_norm = math.sqrt(sum(v * v for v in d_vec.values())) or 1.0
        return num / (q_norm * d_norm)

    def _rrf(self, ranks: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
        """Reciprocal Rank Fusion sobre múltiples listas de rankings."""
        scores: Counter = Counter()
        for ranking in ranks:
            for rank, idx in enumerate(ranking):
                scores[idx] += 1.0 / (k + rank + 1)
        return scores.most_common()

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        agente_objetivo: str | None = None,
    ) -> tuple[list[RetrievedChunk], dict]:
        """Devuelve top-k chunks + metadata del proceso de retrieval."""
        top_k = top_k or settings.rag_top_final
        if not self.chunks:
            self.build()

        variants = expand_query(query)
        query_tokens_all: set[str] = set()
        for v in variants:
            query_tokens_all.update(_tokenize(v))
        q_tokens = list(query_tokens_all)

        # ranking 1: coseno tf-idf
        cos_scores = [(i, self._cosine_tfidf(q_tokens, i)) for i in range(self._N)]
        cos_scores.sort(key=lambda x: -x[1])
        cos_ranking = [i for i, _ in cos_scores[: settings.rag_top_k_vector]]
        cos_map = dict(cos_scores)

        # ranking 2: BM25
        bm_scores = [(i, self._bm25(q_tokens, i)) for i in range(self._N)]
        bm_scores.sort(key=lambda x: -x[1])
        bm_ranking = [i for i, _ in bm_scores[: settings.rag_top_k_bm25]]
        bm_map = dict(bm_scores)

        # ranking 3: knowledge graph (boost por agente objetivo)
        graph_boost: list[int] = []
        if agente_objetivo:
            graph_boost = [i for i, c in enumerate(self.chunks) if c.agente_objetivo == agente_objetivo]
            graph_boost = graph_boost[: settings.rag_top_k_vector]

        rrf_input = [cos_ranking, bm_ranking]
        if graph_boost:
            rrf_input.append(graph_boost)
        fused = self._rrf(rrf_input)

        results: list[RetrievedChunk] = []
        for rank, (idx, fused_score) in enumerate(fused[:top_k]):
            results.append(
                RetrievedChunk(
                    chunk=self.chunks[idx],
                    score=fused_score,
                    score_vector=cos_map.get(idx, 0.0),
                    score_bm25=bm_map.get(idx, 0.0),
                    rank_final=rank + 1,
                )
            )

        max_score = results[0].score if results else 0.0
        passed_threshold = max_score >= settings.rag_min_score

        return results, {
            "query_original": query,
            "query_normalizada": normalize_caribbean(query),
            "variantes_query": variants,
            "n_chunks_total": self._N,
            "rrf_fused": [(idx, round(s, 4)) for idx, s in fused[:10]],
            "max_score": max_score,
            "passed_threshold": passed_threshold,
            "threshold": settings.rag_min_score,
        }


# instancia global cargada al startup
retriever = HybridRetriever()
