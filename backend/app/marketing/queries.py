"""Agregaciones SQL para el dashboard de marketing.

Cada función devuelve un dict serializable. La razón de mantener todas las
queries aquí (y no en cada endpoint) es que el front consume una colección
estable y cualquier optimización (caché, índices) es local a este módulo.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, case, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (
    MktCredito,
    MktInteraccionDigital,
    MktPagoMora,
    MktTransaccion,
    MktUsuario,
)


# ---------- Overview ----------------------------------------------------------

async def overview(session: AsyncSession, dias: int = 30) -> dict[str, Any]:
    desde = datetime(2026, 5, 23) - timedelta(days=dias)

    total_clientes = (await session.execute(select(func.count()).select_from(MktUsuario))).scalar() or 0
    total_creditos = (await session.execute(select(func.count()).select_from(MktCredito))).scalar() or 0
    activos = (await session.execute(
        select(func.count()).select_from(MktCredito).where(MktCredito.estado_credito == "ACTIVO")
    )).scalar() or 0
    saldo_total = (await session.execute(
        select(func.coalesce(func.sum(MktCredito.saldo_actual), 0)).where(MktCredito.estado_credito == "ACTIVO")
    )).scalar() or 0
    monto_aprobado = (await session.execute(
        select(func.coalesce(func.sum(MktCredito.monto_aprobado), 0)).where(MktCredito.estado_credito == "ACTIVO")
    )).scalar() or 0

    n_tx = (await session.execute(
        select(func.count()).select_from(MktTransaccion).where(MktTransaccion.fecha >= desde)
    )).scalar() or 0
    monto_tx = (await session.execute(
        select(func.coalesce(func.sum(MktTransaccion.monto), 0)).where(MktTransaccion.fecha >= desde)
    )).scalar() or 0
    ticket_promedio = (monto_tx / n_tx) if n_tx else 0

    en_mora = (await session.execute(
        select(func.count(distinct(MktCredito.cliente_id))).where(MktCredito.mora_dias > 0)
    )).scalar() or 0
    pct_mora = (en_mora / total_clientes * 100) if total_clientes else 0

    castigados = (await session.execute(
        select(func.count()).select_from(MktCredito).where(MktCredito.estado_credito == "CASTIGADO")
    )).scalar() or 0

    # NPS proxy: % de clientes con interacciones en últimos 30 días sin abandono ni error
    interacciones_recientes = (await session.execute(
        select(func.count()).select_from(MktInteraccionDigital).where(MktInteraccionDigital.fecha >= desde)
    )).scalar() or 0
    interacciones_problema = (await session.execute(
        select(func.count()).select_from(MktInteraccionDigital).where(
            and_(MktInteraccionDigital.fecha >= desde,
                 (MktInteraccionDigital.abandono == True) | (MktInteraccionDigital.error == True))
        )
    )).scalar() or 0
    salud_digital = ((interacciones_recientes - interacciones_problema) / interacciones_recientes * 100) if interacciones_recientes else 0

    return {
        "ventana_dias": dias,
        "total_clientes": total_clientes,
        "total_creditos": total_creditos,
        "creditos_activos": activos,
        "creditos_castigados": castigados,
        "saldo_cartera_cop": float(saldo_total),
        "monto_aprobado_cartera_cop": float(monto_aprobado),
        "transacciones_ultimos_dias": n_tx,
        "monto_transacciones_cop": float(monto_tx),
        "ticket_promedio_cop": float(ticket_promedio),
        "clientes_en_mora": en_mora,
        "pct_clientes_en_mora": round(pct_mora, 2),
        "salud_digital_pct": round(salud_digital, 2),
    }


# ---------- Segmentación demográfica -----------------------------------------

async def segmentacion(session: AsyncSession) -> dict[str, Any]:
    # Por segmento comercial
    por_segmento = (await session.execute(
        select(MktUsuario.segmento, func.count(), func.avg(MktUsuario.ingresos_mensuales))
        .group_by(MktUsuario.segmento)
    )).all()

    # Por género
    por_genero = (await session.execute(
        select(MktUsuario.genero, func.count()).group_by(MktUsuario.genero)
    )).all()

    # Por estrato
    por_estrato = (await session.execute(
        select(MktUsuario.estrato, func.count()).group_by(MktUsuario.estrato).order_by(MktUsuario.estrato)
    )).all()

    # Por ciudad (top 10)
    por_ciudad = (await session.execute(
        select(MktUsuario.ciudad, func.count()).group_by(MktUsuario.ciudad).order_by(func.count().desc()).limit(10)
    )).all()

    # Por rango etario
    rangos = case(
        (MktUsuario.edad < 25, "18-24"),
        (MktUsuario.edad < 35, "25-34"),
        (MktUsuario.edad < 45, "35-44"),
        (MktUsuario.edad < 55, "45-54"),
        (MktUsuario.edad < 65, "55-64"),
        else_="65+",
    ).label("rango_edad")
    por_edad = (await session.execute(
        select(rangos, func.count()).group_by(rangos).order_by(rangos)
    )).all()

    # Por estado civil
    por_estado_civil = (await session.execute(
        select(MktUsuario.estado_civil, func.count())
        .group_by(MktUsuario.estado_civil).order_by(func.count().desc())
    )).all()

    # Por ocupación (top 10)
    por_ocupacion = (await session.execute(
        select(MktUsuario.ocupacion, func.count())
        .group_by(MktUsuario.ocupacion).order_by(func.count().desc()).limit(10)
    )).all()

    return {
        "por_segmento": [
            {"segmento": s, "clientes": c, "ingreso_promedio_cop": round(float(ing or 0), 0)}
            for s, c, ing in por_segmento
        ],
        "por_genero": [{"genero": g, "clientes": c} for g, c in por_genero],
        "por_estrato": [{"estrato": e, "clientes": c} for e, c in por_estrato],
        "por_ciudad": [{"ciudad": c, "clientes": n} for c, n in por_ciudad],
        "por_rango_edad": [{"rango": r, "clientes": c} for r, c in por_edad],
        "por_estado_civil": [{"estado_civil": e, "clientes": c} for e, c in por_estado_civil],
        "por_ocupacion": [{"ocupacion": o, "clientes": c} for o, c in por_ocupacion],
    }


# ---------- Comportamiento transaccional -------------------------------------

async def comportamiento(session: AsyncSession, dias: int = 90) -> dict[str, Any]:
    desde = datetime(2026, 5, 23) - timedelta(days=dias)

    por_categoria = (await session.execute(
        select(MktTransaccion.categoria, func.count(), func.sum(MktTransaccion.monto))
        .where(MktTransaccion.fecha >= desde)
        .group_by(MktTransaccion.categoria).order_by(func.sum(MktTransaccion.monto).desc())
    )).all()

    por_canal = (await session.execute(
        select(MktTransaccion.canal, func.count(), func.sum(MktTransaccion.monto))
        .where(MktTransaccion.fecha >= desde)
        .group_by(MktTransaccion.canal).order_by(func.count().desc())
    )).all()

    por_tipo = (await session.execute(
        select(MktTransaccion.tipo_transaccion, func.count(), func.sum(MktTransaccion.monto))
        .where(MktTransaccion.fecha >= desde)
        .group_by(MktTransaccion.tipo_transaccion).order_by(func.count().desc())
    )).all()

    top_comercios = (await session.execute(
        select(MktTransaccion.comercio, MktTransaccion.categoria, func.count(), func.sum(MktTransaccion.monto))
        .where(MktTransaccion.fecha >= desde)
        .group_by(MktTransaccion.comercio, MktTransaccion.categoria)
        .order_by(func.sum(MktTransaccion.monto).desc()).limit(15)
    )).all()

    por_dispositivo = (await session.execute(
        select(MktTransaccion.dispositivo, func.count())
        .where(MktTransaccion.fecha >= desde)
        .group_by(MktTransaccion.dispositivo).order_by(func.count().desc())
    )).all()

    # Serie temporal: monto por día últimas 12 semanas
    serie = (await session.execute(
        select(
            func.date(MktTransaccion.fecha).label("dia"),
            func.sum(MktTransaccion.monto),
        ).where(MktTransaccion.fecha >= desde)
        .group_by("dia").order_by("dia")
    )).all()

    return {
        "ventana_dias": dias,
        "por_categoria": [
            {"categoria": c, "transacciones": n, "monto_total_cop": float(m or 0)}
            for c, n, m in por_categoria
        ],
        "por_canal": [{"canal": c, "transacciones": n, "monto_total_cop": float(m or 0)} for c, n, m in por_canal],
        "por_tipo": [{"tipo": t, "transacciones": n, "monto_total_cop": float(m or 0)} for t, n, m in por_tipo],
        "top_comercios": [
            {"comercio": com, "categoria": cat, "transacciones": n, "monto_total_cop": float(m or 0)}
            for com, cat, n, m in top_comercios
        ],
        "por_dispositivo": [{"dispositivo": d, "transacciones": n} for d, n in por_dispositivo],
        "serie_diaria": [{"dia": str(d), "monto_cop": float(m or 0)} for d, m in serie],
    }


# ---------- Cartera & Mora ----------------------------------------------------

async def cartera(session: AsyncSession) -> dict[str, Any]:
    por_tipo = (await session.execute(
        select(MktCredito.tipo_credito, func.count(), func.sum(MktCredito.saldo_actual), func.avg(MktCredito.tasa_interes))
        .group_by(MktCredito.tipo_credito).order_by(func.sum(MktCredito.saldo_actual).desc())
    )).all()

    # Mora por segmento (join)
    mora_por_segmento = (await session.execute(
        select(
            MktUsuario.segmento,
            func.count(MktCredito.credito_id).label("creditos"),
            func.sum(case((MktCredito.mora_dias > 0, 1), else_=0)).label("en_mora"),
            func.coalesce(func.sum(MktCredito.saldo_actual), 0).label("saldo"),
        ).join(MktCredito, MktCredito.cliente_id == MktUsuario.cliente_id)
        .group_by(MktUsuario.segmento)
    )).all()

    # Distribución de mora por bandas
    bandas = case(
        (MktCredito.mora_dias == 0, "Al día"),
        (MktCredito.mora_dias <= 30, "1-30 días"),
        (MktCredito.mora_dias <= 60, "31-60 días"),
        (MktCredito.mora_dias <= 90, "61-90 días"),
        else_="90+ días",
    ).label("banda")
    por_banda = (await session.execute(
        select(bandas, func.count(), func.sum(MktCredito.saldo_actual))
        .group_by(bandas).order_by(bandas)
    )).all()

    promesas = (await session.execute(
        select(
            func.count(case((MktPagoMora.promesa_pago == True, 1))),
            func.count(case((MktPagoMora.incumplio_promesa == True, 1))),
        )
    )).first()

    return {
        "por_tipo_credito": [
            {"tipo": t, "creditos": n, "saldo_cop": float(s or 0), "tasa_promedio_ea": round(float(tasa or 0), 2)}
            for t, n, s, tasa in por_tipo
        ],
        "mora_por_segmento": [
            {
                "segmento": seg, "creditos": int(c), "en_mora": int(em),
                "pct_mora": round((em / c * 100) if c else 0, 2),
                "saldo_cop": float(s or 0),
            }
            for seg, c, em, s in mora_por_segmento
        ],
        "distribucion_mora": [{"banda": b, "creditos": n, "saldo_cop": float(s or 0)} for b, n, s in por_banda],
        "promesas": {
            "total_promesas_pago": int(promesas[0]) if promesas else 0,
            "incumplidas": int(promesas[1]) if promesas else 0,
        },
    }


# ---------- Engagement digital -----------------------------------------------

async def engagement(session: AsyncSession, dias: int = 90) -> dict[str, Any]:
    desde = datetime(2026, 5, 23) - timedelta(days=dias)

    por_canal = (await session.execute(
        select(
            MktInteraccionDigital.canal,
            func.count(),
            func.avg(MktInteraccionDigital.tiempo_sesion),
            func.sum(case((MktInteraccionDigital.abandono == True, 1), else_=0)),
            func.sum(case((MktInteraccionDigital.error == True, 1), else_=0)),
        )
        .where(MktInteraccionDigital.fecha >= desde)
        .group_by(MktInteraccionDigital.canal)
    )).all()

    por_accion = (await session.execute(
        select(MktInteraccionDigital.accion, func.count())
        .where(MktInteraccionDigital.fecha >= desde)
        .group_by(MktInteraccionDigital.accion).order_by(func.count().desc()).limit(10)
    )).all()

    por_dispositivo = (await session.execute(
        select(MktInteraccionDigital.dispositivo, func.count())
        .where(MktInteraccionDigital.fecha >= desde)
        .group_by(MktInteraccionDigital.dispositivo).order_by(func.count().desc())
    )).all()

    return {
        "ventana_dias": dias,
        "por_canal": [
            {
                "canal": c, "eventos": n,
                "tiempo_sesion_avg_s": round(float(t or 0), 1),
                "abandonos": int(a or 0), "errores": int(e or 0),
                "tasa_abandono_pct": round((a / n * 100) if n else 0, 2),
                "tasa_error_pct": round((e / n * 100) if n else 0, 2),
            }
            for c, n, t, a, e in por_canal
        ],
        "top_acciones": [{"accion": a, "eventos": n} for a, n in por_accion],
        "por_dispositivo": [{"dispositivo": d, "eventos": n} for d, n in por_dispositivo],
    }


# ---------- Cross-sell opportunities ------------------------------------------

async def cross_sell(session: AsyncSession, limite: int = 20) -> dict[str, Any]:
    """Detecta oportunidades de venta cruzada.

    Reglas implementadas:
    - Clientes PERSONAL o PREMIUM sin TC pero con ingresos > 3M.
    - Clientes con TC + saldo bajo pero sin crédito de consumo (upgrade)
    - Clientes con CDT/ahorro alto pero sin TC.

    Implementación: obtenemos los cliente_id con TC/CONSUMO activos primero,
    luego filtramos en Python (evita complicaciones de auto-correlate en SQLAlchemy
    sin sacrificar performance para 1K clientes — listas pequeñas).
    """
    # IDs de clientes con TC activa
    tc_ids = set((await session.execute(
        select(MktCredito.cliente_id).where(
            MktCredito.tipo_credito == "TC",
            MktCredito.estado_credito == "ACTIVO",
        )
    )).scalars().all())

    # IDs de clientes con consumo activo
    consumo_ids = set((await session.execute(
        select(MktCredito.cliente_id).where(
            MktCredito.tipo_credito == "CONSUMO",
            MktCredito.estado_credito == "ACTIVO",
        )
    )).scalars().all())

    # IDs de TC sin mora
    tc_sin_mora_ids = set((await session.execute(
        select(MktCredito.cliente_id).where(
            MktCredito.tipo_credito == "TC",
            MktCredito.estado_credito == "ACTIVO",
            MktCredito.mora_dias == 0,
        )
    )).scalars().all())

    # 1) Sin tarjeta de crédito y con ingresos altos
    res1 = await session.execute(
        select(MktUsuario)
        .where(
            MktUsuario.ingresos_mensuales >= 3_000_000,
            MktUsuario.segmento.in_(["PERSONAL", "PREMIUM", "PYME"]),
        )
        .order_by(MktUsuario.ingresos_mensuales.desc())
        .limit(limite * 3)
    )
    sin_tc = []
    for u in res1.scalars().all():
        if u.cliente_id in tc_ids:
            continue
        sin_tc.append({
            "cliente_id": u.cliente_id, "nombre": u.nombre, "segmento": u.segmento,
            "ciudad": u.ciudad, "ingresos_cop": u.ingresos_mensuales,
            "oferta_sugerida": "Tarjeta Gold/Platinum Serfinanza",
        })
        if len(sin_tc) >= limite:
            break

    # 2) TC al día pero sin crédito de consumo
    res2 = await session.execute(
        select(MktUsuario)
        .where(
            MktUsuario.cliente_id.in_(tc_sin_mora_ids),
            MktUsuario.ingresos_mensuales >= 2_000_000,
        )
        .order_by(MktUsuario.ingresos_mensuales.desc())
        .limit(limite * 3)
    )
    upgrade_consumo = []
    for u in res2.scalars().all():
        if u.cliente_id in consumo_ids:
            continue
        upgrade_consumo.append({
            "cliente_id": u.cliente_id, "nombre": u.nombre, "segmento": u.segmento,
            "ciudad": u.ciudad, "ingresos_cop": u.ingresos_mensuales,
            "oferta_sugerida": "Crédito de Libre Inversión con tasa preferencial",
        })
        if len(upgrade_consumo) >= limite:
            break

    # 3) Clientes PREMIUM sin tarjeta Platinum (asumimos por ingresos altos)
    res3 = await session.execute(
        select(MktUsuario)
        .where(
            MktUsuario.segmento == "PREMIUM",
            MktUsuario.ingresos_mensuales >= 10_000_000,
        )
        .limit(limite)
    )
    premium_upsell = [
        {
            "cliente_id": u.cliente_id, "nombre": u.nombre, "segmento": u.segmento,
            "ciudad": u.ciudad, "ingresos_cop": u.ingresos_mensuales,
            "oferta_sugerida": "Banca Patrimonial + SuperCDT 12,80% E.A.",
        }
        for u in res3.scalars().all()
    ]

    return {
        "sin_tarjeta_credito": sin_tc,
        "elegibles_credito_consumo": upgrade_consumo,
        "premium_para_banca_patrimonial": premium_upsell,
    }


# ---------- Listado / búsqueda de clientes -----------------------------------

async def listar_clientes(
    session: AsyncSession, *,
    segmento: str | None = None, ciudad: str | None = None, genero: str | None = None,
    estrato_min: int | None = None, ingresos_min: float | None = None,
    limit: int = 100, offset: int = 0,
) -> dict[str, Any]:
    q = select(MktUsuario)
    if segmento: q = q.where(MktUsuario.segmento == segmento)
    if ciudad: q = q.where(MktUsuario.ciudad == ciudad)
    if genero: q = q.where(MktUsuario.genero == genero)
    if estrato_min is not None: q = q.where(MktUsuario.estrato >= estrato_min)
    if ingresos_min is not None: q = q.where(MktUsuario.ingresos_mensuales >= ingresos_min)
    total = (await session.execute(select(func.count()).select_from(q.subquery()))).scalar() or 0
    q = q.order_by(MktUsuario.ingresos_mensuales.desc()).limit(limit).offset(offset)
    res = (await session.execute(q)).scalars().all()
    return {
        "total": total, "limit": limit, "offset": offset,
        "clientes": [
            {
                "cliente_id": u.cliente_id, "nombre": u.nombre, "edad": u.edad,
                "genero": u.genero, "ciudad": u.ciudad, "departamento": u.departamento,
                "estrato": u.estrato, "ocupacion": u.ocupacion,
                "ingresos_mensuales": u.ingresos_mensuales, "segmento": u.segmento,
                "antiguedad_meses": u.antiguedad_cliente,
                "estado_civil": u.estado_civil,
            } for u in res
        ],
    }
