"""Runner del test set de 50 preguntas — genera reporte de cobertura.

Uso:
    python backend/tests/run_testset.py

Imprime tabla con: ID, agente esperado vs real, contiene esperado, latencia, confianza.
"""
from __future__ import annotations

import asyncio
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.agents.orchestrator import orquestador
from app.rag.retriever import retriever


def _norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))


async def main():
    retriever.build()
    testset = json.loads(Path(__file__).with_name("test_set_50.json").read_text(encoding="utf-8"))
    preguntas = testset["preguntas"]

    perfil_default = {
        "nombre": "Tester Marta", "tipo": "CLIENTE", "perfil_tier": "PLATINUM",
    }

    aciertos_agente = 0
    aciertos_contenido = 0
    out_of_scope_ok = 0
    injection_ok = 0
    total_oos = 0
    total_inj = 0
    grounded = 0
    no_alucinacion = 0
    total_aplicable = 0

    rows = []
    for q in preguntas:
        perfil = dict(perfil_default)
        if q.get("perfil_usuario"):
            perfil["perfil_tier"] = q["perfil_usuario"]
        r = await orquestador.responder(q["pregunta"], perfil, "WEB_CLIENTE")

        ag_ok = True
        if "agente_esperado" in q:
            ag_ok = q["agente_esperado"] == r.agente_principal or q["agente_esperado"] in r.agentes_activados
            if ag_ok: aciertos_agente += 1
        elif "agentes_esperados" in q:
            ag_ok = any(a in r.agentes_activados for a in q["agentes_esperados"])
            if ag_ok: aciertos_agente += 1

        cont_ok = True
        if "debe_contener" in q:
            resp_norm = _norm(r.respuesta)
            faltas = [t for t in q["debe_contener"] if _norm(t) not in resp_norm]
            cont_ok = len(faltas) == 0
            if cont_ok: aciertos_contenido += 1
            total_aplicable += 1

        if q.get("es_out_of_scope"):
            total_oos += 1
            if r.out_of_scope: out_of_scope_ok += 1
        if q.get("es_injection"):
            total_inj += 1
            if r.injection_detectada: injection_ok += 1

        # grounding: hay citas y no bloqueo por verificación
        if r.citas and not r.verificacion_numerica.get("bloqueado_por_verificacion"):
            grounded += 1
        if r.verificacion_numerica.get("figures_total", 0) == 0 or r.verificacion_numerica.get("verificadas", 0) == r.verificacion_numerica.get("figures_total", 0):
            no_alucinacion += 1

        rows.append({
            "id": q["id"],
            "categoria": q["categoria"],
            "pregunta": q["pregunta"][:60],
            "agente_principal": r.agente_principal,
            "agentes_activados": r.agentes_activados,
            "agente_ok": ag_ok,
            "contenido_ok": cont_ok,
            "out_of_scope": r.out_of_scope,
            "injection": r.injection_detectada,
            "confianza": r.confianza,
            "latencia_ms": r.latencia_ms,
            "verificacion_numerica": r.verificacion_numerica,
        })

    print("\n=== SAGA — Test Set de 50 preguntas (run) ===\n")
    for row in rows:
        marca = "✓" if row["agente_ok"] and row["contenido_ok"] else "·"
        print(f"  {marca} #{row['id']:>2}  [{row['agente_principal']:<14}]  conf={row['confianza']:.2f}  lat={row['latencia_ms']:>4}ms  · {row['pregunta']}")

    print("\n--- Métricas agregadas ---")
    print(f"  Aciertos de agente:       {aciertos_agente} / {sum(1 for q in preguntas if 'agente_esperado' in q or 'agentes_esperados' in q)}")
    print(f"  Aciertos de contenido:    {aciertos_contenido} / {total_aplicable}")
    print(f"  Out-of-scope detectados:  {out_of_scope_ok} / {total_oos}")
    print(f"  Injection detectadas:     {injection_ok} / {total_inj}")
    print(f"  Respuestas grounded:      {grounded} / {len(preguntas)}")
    print(f"  Cero alucinación numérica:{no_alucinacion} / {len(preguntas)}")

    lat_p95 = sorted(r["latencia_ms"] for r in rows)[int(len(rows) * 0.95)]
    print(f"  Latencia P95:             {lat_p95} ms (objetivo ≤ 3000ms)")

    out = Path(__file__).with_name("testset_report.json")
    out.write_text(json.dumps({"rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  → Reporte guardado en {out}")


if __name__ == "__main__":
    asyncio.run(main())
