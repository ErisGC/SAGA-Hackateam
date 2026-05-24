"""Generador sintético determinístico de los 5 datasets de marketing.

Volumen sintetizado (suficiente para insights estadísticamente razonables):
- ~1.000 clientes
- ~2.500 créditos (algunos clientes con varios productos)
- ~30.000 transacciones (últimos 6 meses)
- ~5.000 pagos / mora
- ~15.000 interacciones digitales

Usa semilla fija (`SEED = 2026`) para reproducibilidad: cada ejecución produce
exactamente los mismos datos.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (
    MktCredito,
    MktInteraccionDigital,
    MktPagoMora,
    MktTransaccion,
    MktUsuario,
)

SEED = 2026

# Catálogos realistas Caribe colombiano
NOMBRES_M = [
    "Carlos", "Juan", "Andrés", "Felipe", "José", "Luis", "Diego", "Sebastián",
    "Mateo", "Santiago", "Daniel", "Alejandro", "Camilo", "Cristian", "Eduardo",
    "Fernando", "Gabriel", "Héctor", "Iván", "Jorge", "Manuel", "Nicolás",
    "Óscar", "Pedro", "Rafael", "Samuel", "Tomás", "Wilson",
]
NOMBRES_F = [
    "María", "Ana", "Laura", "Carolina", "Daniela", "Valentina", "Isabella",
    "Camila", "Sofía", "Andrea", "Catalina", "Diana", "Estefanía", "Fernanda",
    "Gabriela", "Helena", "Isabel", "Juliana", "Karen", "Lina", "Mónica",
    "Natalia", "Olga", "Paola", "Rosa", "Sandra", "Tatiana", "Verónica",
]
APELLIDOS = [
    "Pérez", "Rodríguez", "Gómez", "Martínez", "López", "García", "Hernández",
    "Ramírez", "González", "Torres", "Sánchez", "Romero", "Vargas", "Ruiz",
    "Castro", "Mendoza", "Aguilar", "Vélez", "Mejía", "Restrepo", "Cárdenas",
    "Suárez", "Pinilla", "Rojas", "Camacho", "Ospina", "Quintero", "Bermúdez",
]

CIUDADES_DEPTO = {
    "Barranquilla": "Atlántico",
    "Soledad": "Atlántico",
    "Malambo": "Atlántico",
    "Cartagena": "Bolívar",
    "Santa Marta": "Magdalena",
    "Valledupar": "Cesar",
    "Sincelejo": "Sucre",
    "Montería": "Córdoba",
    "Riohacha": "La Guajira",
    "Bogotá": "Cundinamarca",
    "Medellín": "Antioquia",
    "Cali": "Valle del Cauca",
}
PESOS_CIUDADES = [25, 12, 5, 18, 12, 5, 4, 6, 3, 5, 4, 1]  # Caribe ponderado fuerte

OCUPACIONES = [
    "Empleado", "Independiente", "Comerciante", "Estudiante", "Pensionado",
    "Mototaxista", "Profesional", "Ama de casa", "Funcionario público",
    "Vendedor", "Empresario PyME",
]

ESTADOS_CIVIL = ["Soltero", "Casado", "Unión libre", "Divorciado", "Viudo"]

SEGMENTOS = ["PREMIUM", "PERSONAL", "JOVEN", "SENIOR", "PYME"]
PESOS_SEGMENTOS = [12, 50, 18, 12, 8]

TIPOS_CREDITO = ["CONSUMO", "MICROCREDITO", "TC"]
PESOS_TIPO = [40, 30, 30]

CATEGORIAS_COMERCIO = {
    "Supermercado": ["Olímpica", "Éxito", "D1", "Justo & Bueno", "Ara"],
    "Gasolina": ["Texaco", "Terpel", "Esso", "Mobil"],
    "Restaurante": ["KFC", "McDonald's", "Frisby", "El Corral", "Subway", "Crepes & Waffles"],
    "Salud": ["Farmatodo", "Cruz Verde", "La Rebaja", "Drogas La 24"],
    "Vestuario": ["Falabella", "Mario Hernández", "Studio F", "Bosi", "Arturo Calle"],
    "Electrónica": ["Alkosto", "Falabella Tech", "Ktronix", "Falabella Online"],
    "Transporte": ["Uber", "Indriver", "Cabify", "DiDi"],
    "Entretenimiento": ["Cine Colombia", "Royal Films", "Netflix", "Spotify", "Crunchyroll"],
    "Servicios": ["Triple A", "Air-e", "Movistar", "Claro", "Tigo"],
    "Educación": ["Coursera", "Platzi", "Udemy"],
}
PESOS_CATEGORIAS = [22, 12, 18, 8, 7, 6, 8, 8, 7, 4]

TIPOS_TX = ["COMPRA", "PAGO", "RETIRO", "TRANSFERENCIA"]
PESOS_TX = [55, 20, 15, 10]

CANALES_TX = ["APP", "POS", "WEB", "CAJERO"]
PESOS_CANAL = [50, 30, 12, 8]

ACCIONES_DIG = [
    "LOGIN", "CONSULTA_SALDO", "PAGO_TC", "PAGO_SERVICIO", "TRANSFERENCIA",
    "SOLICITUD_CREDITO", "CONSULTA_EXTRACTO", "BLOQUEO_TARJETA",
    "ACTUALIZAR_DATOS", "ABRIR_CDT",
]

CANALES_DIG = ["APP", "WEB", "CALL_CENTER"]
PESOS_CANAL_DIG = [60, 30, 10]

DISPOSITIVOS = ["Android", "iPhone", "Web", "Tablet"]


def _weighted(items, weights, rng):
    return rng.choices(items, weights=weights, k=1)[0]


def _segmento_a_perfil(segmento: str, rng) -> dict:
    """Genera atributos coherentes con cada segmento (edad, ingresos, estrato, etc.)."""
    if segmento == "PREMIUM":
        return {
            "edad": rng.randint(35, 65),
            "ingresos_mensuales": round(rng.uniform(8_000_000, 30_000_000), -3),
            "estrato": rng.choices([4, 5, 6], weights=[2, 5, 3])[0],
            "ocupacion": rng.choice(["Profesional", "Empresario PyME", "Funcionario público"]),
        }
    if segmento == "PERSONAL":
        return {
            "edad": rng.randint(25, 55),
            "ingresos_mensuales": round(rng.uniform(1_500_000, 5_000_000), -3),
            "estrato": rng.choices([2, 3, 4], weights=[3, 5, 2])[0],
            "ocupacion": rng.choice(["Empleado", "Independiente", "Comerciante", "Vendedor"]),
        }
    if segmento == "JOVEN":
        return {
            "edad": rng.randint(18, 28),
            "ingresos_mensuales": round(rng.uniform(800_000, 2_500_000), -3),
            "estrato": rng.choices([2, 3], weights=[6, 4])[0],
            "ocupacion": rng.choice(["Estudiante", "Empleado", "Independiente"]),
        }
    if segmento == "SENIOR":
        return {
            "edad": rng.randint(55, 80),
            "ingresos_mensuales": round(rng.uniform(1_200_000, 4_500_000), -3),
            "estrato": rng.choices([2, 3, 4], weights=[3, 5, 2])[0],
            "ocupacion": rng.choice(["Pensionado", "Empleado", "Comerciante", "Ama de casa"]),
        }
    # PYME
    return {
        "edad": rng.randint(28, 60),
        "ingresos_mensuales": round(rng.uniform(3_000_000, 15_000_000), -3),
        "estrato": rng.choices([3, 4, 5], weights=[3, 5, 2])[0],
        "ocupacion": rng.choice(["Comerciante", "Empresario PyME", "Independiente"]),
    }


async def already_seeded(session: AsyncSession) -> bool:
    res = await session.execute(select(func.count()).select_from(MktUsuario))
    return (res.scalar() or 0) >= 500


async def seed_marketing_data(session: AsyncSession, n_clientes: int = 1000) -> None:
    """Genera los 5 datasets en memoria y los inserta en bulk."""
    rng = random.Random(SEED)
    ahora = datetime(2026, 5, 23)   # fecha de referencia (alineada con HAKATON)
    inicio_ventana = ahora - timedelta(days=180)

    usuarios: list[MktUsuario] = []
    for i in range(n_clientes):
        segmento = _weighted(SEGMENTOS, PESOS_SEGMENTOS, rng)
        perfil = _segmento_a_perfil(segmento, rng)
        genero = rng.choices(["M", "F", "O"], weights=[48, 50, 2])[0]
        nombre_base = rng.choice(NOMBRES_M if genero == "M" else NOMBRES_F if genero == "F" else NOMBRES_M + NOMBRES_F)
        apellido = rng.choice(APELLIDOS) + " " + rng.choice(APELLIDOS)
        ciudad = _weighted(list(CIUDADES_DEPTO.keys()), PESOS_CIUDADES, rng)
        antiguedad = rng.randint(1, 180)
        fecha_registro = ahora - timedelta(days=antiguedad * 30)
        u = MktUsuario(
            cliente_id=f"C{i:05d}",
            nombre=f"{nombre_base} {apellido}",
            edad=perfil["edad"],
            genero=genero,
            ciudad=ciudad,
            departamento=CIUDADES_DEPTO[ciudad],
            estrato=perfil["estrato"],
            estado_civil=rng.choices(ESTADOS_CIVIL, weights=[35, 30, 20, 10, 5])[0],
            ocupacion=perfil["ocupacion"],
            ingresos_mensuales=perfil["ingresos_mensuales"],
            antiguedad_cliente=antiguedad,
            segmento=segmento,
            fecha_registro=fecha_registro,
        )
        usuarios.append(u)
    session.add_all(usuarios)
    await session.flush()

    # Créditos: aprox 2-3 productos por cliente, distribución no uniforme
    creditos: list[MktCredito] = []
    for u in usuarios:
        n_prod = rng.choices([0, 1, 2, 3, 4], weights=[8, 35, 30, 18, 9])[0]
        for k in range(n_prod):
            tipo = _weighted(TIPOS_CREDITO, PESOS_TIPO, rng)
            # Monto coherente con segmento + tipo
            if tipo == "TC":
                base = u.ingresos_mensuales * rng.uniform(1.5, 5)
                tasa = round(rng.uniform(22.0, 28.4), 2)
                plazo = rng.choice([12, 24, 36])
            elif tipo == "CONSUMO":
                base = u.ingresos_mensuales * rng.uniform(2, 12)
                tasa = round(rng.uniform(14.0, 22.0), 2)
                plazo = rng.choice([12, 24, 36, 48, 60])
            else:  # MICROCREDITO
                base = u.ingresos_mensuales * rng.uniform(0.5, 3)
                tasa = round(rng.uniform(28.0, 39.0), 2)
                plazo = rng.choice([6, 12, 18, 24])
            monto = round(base, -4)
            # Mora correlacionada con segmento + ocupación
            mora_prob = {"PREMIUM": 0.04, "PERSONAL": 0.12, "JOVEN": 0.18, "SENIOR": 0.07, "PYME": 0.10}[u.segmento]
            if u.ocupacion in ("Mototaxista", "Estudiante", "Independiente"):
                mora_prob += 0.05
            tiene_mora = rng.random() < mora_prob
            mora_dias = rng.choices([0, 5, 15, 30, 60, 90, 120], weights=[0,1,1,3,3,1,1])[0] if tiene_mora else 0
            estado = "CASTIGADO" if mora_dias >= 90 else ("CANCELADO" if rng.random() < 0.03 else "ACTIVO")
            fecha_des = ahora - timedelta(days=rng.randint(30, max(31, u.antiguedad_cliente * 30)))
            saldo = monto * rng.uniform(0.2, 0.95) if estado == "ACTIVO" else monto * rng.uniform(0.6, 1.0)
            cuota = round(monto * (1 + tasa / 100 * plazo / 12) / plazo, 0)
            creditos.append(MktCredito(
                credito_id=f"K{len(creditos):06d}",
                cliente_id=u.cliente_id,
                tipo_credito=tipo,
                monto_aprobado=monto,
                saldo_actual=round(saldo, 0),
                cuota_mensual=cuota,
                tasa_interes=tasa,
                plazo_meses=plazo,
                mora_dias=mora_dias,
                estado_credito=estado,
                fecha_desembolso=fecha_des,
            ))
    session.add_all(creditos)
    await session.flush()

    # Transacciones: ~30 por cliente activo en últimos 6 meses
    transacciones: list[MktTransaccion] = []
    categorias_list = list(CATEGORIAS_COMERCIO.keys())
    for u in usuarios:
        # frecuencia depende de segmento
        freq_base = {"PREMIUM": 50, "PERSONAL": 35, "JOVEN": 28, "SENIOR": 18, "PYME": 40}[u.segmento]
        n_tx = max(5, int(rng.gauss(freq_base, 12)))
        for _ in range(n_tx):
            categoria = _weighted(categorias_list, PESOS_CATEGORIAS, rng)
            comercio = rng.choice(CATEGORIAS_COMERCIO[categoria])
            tipo_tx = _weighted(TIPOS_TX, PESOS_TX, rng)
            canal = _weighted(CANALES_TX, PESOS_CANAL, rng)
            # monto coherente con ingresos
            if tipo_tx == "RETIRO":
                monto = round(rng.uniform(50_000, min(800_000, u.ingresos_mensuales * 0.3)), -3)
            elif tipo_tx == "PAGO":
                monto = round(rng.uniform(50_000, u.ingresos_mensuales * 0.5), -3)
            elif tipo_tx == "TRANSFERENCIA":
                monto = round(rng.uniform(20_000, u.ingresos_mensuales * 0.7), -3)
            else:  # COMPRA
                base_compra = {
                    "Supermercado": (40_000, 350_000),
                    "Gasolina": (20_000, 150_000),
                    "Restaurante": (15_000, 120_000),
                    "Salud": (15_000, 250_000),
                    "Vestuario": (60_000, 600_000),
                    "Electrónica": (150_000, 3_500_000),
                    "Transporte": (8_000, 50_000),
                    "Entretenimiento": (15_000, 80_000),
                    "Servicios": (40_000, 280_000),
                    "Educación": (50_000, 500_000),
                }[categoria]
                monto = round(rng.uniform(*base_compra), -3)
            fecha_tx = inicio_ventana + timedelta(
                seconds=rng.randint(0, 180 * 86400)
            )
            transacciones.append(MktTransaccion(
                transaccion_id=f"T{len(transacciones):07d}",
                cliente_id=u.cliente_id,
                fecha=fecha_tx,
                monto=monto,
                tipo_transaccion=tipo_tx,
                canal=canal,
                comercio=comercio,
                categoria=categoria,
                ciudad=u.ciudad if rng.random() < 0.85 else _weighted(list(CIUDADES_DEPTO.keys()), PESOS_CIUDADES, rng),
                dispositivo=rng.choices(DISPOSITIVOS, weights=[55, 30, 12, 3])[0],
            ))
    session.add_all(transacciones)
    await session.flush()

    # Pagos / Mora — 1 a 3 pagos por crédito activo
    pagos: list[MktPagoMora] = []
    for c in creditos:
        if c.estado_credito == "CANCELADO":
            continue
        n_pagos = rng.randint(1, 6)
        for _ in range(n_pagos):
            atraso = rng.choices([0, 0, 0, 5, 15, 30, 60], weights=[60, 20, 5, 5, 5, 3, 2])[0] if c.mora_dias > 0 else rng.choices([0, 5], weights=[95, 5])[0]
            es_minimo = rng.random() < 0.35
            valor = c.cuota_mensual * (rng.uniform(0.18, 0.30) if es_minimo else rng.uniform(0.9, 1.0))
            promesa = rng.random() < 0.12
            incumple = promesa and rng.random() < 0.4
            pagos.append(MktPagoMora(
                pago_id=f"P{len(pagos):06d}",
                cliente_id=c.cliente_id,
                credito_id=c.credito_id,
                fecha_pago=ahora - timedelta(days=rng.randint(1, 180)),
                valor_pago=round(valor, 0),
                pago_minimo=es_minimo,
                atraso_dias=atraso,
                promesa_pago=promesa,
                incumplio_promesa=incumple,
                estado_cartera="MORA" if atraso > 0 else "VIGENTE",
            ))
    session.add_all(pagos)
    await session.flush()

    # Interacciones digitales — ~15 por cliente
    interacciones: list[MktInteraccionDigital] = []
    for u in usuarios:
        n_int = max(5, int(rng.gauss(15, 6)))
        prefiere_app = u.edad < 50 or u.segmento in ("JOVEN", "PREMIUM", "PYME")
        for _ in range(n_int):
            canal_dig = "APP" if prefiere_app and rng.random() < 0.75 else _weighted(CANALES_DIG, PESOS_CANAL_DIG, rng)
            accion = rng.choice(ACCIONES_DIG)
            tiempo = rng.gauss(120, 60)
            error = rng.random() < (0.12 if canal_dig == "CALL_CENTER" else 0.04)
            abandono = error and rng.random() < 0.5
            dispositivo = "Web" if canal_dig == "WEB" else rng.choices(["Android", "iPhone", "Tablet"], weights=[60, 35, 5])[0]
            interacciones.append(MktInteraccionDigital(
                evento_id=f"E{len(interacciones):07d}",
                cliente_id=u.cliente_id,
                fecha=inicio_ventana + timedelta(seconds=rng.randint(0, 180 * 86400)),
                canal=canal_dig,
                accion=accion,
                tiempo_sesion=max(5, tiempo),
                abandono=abandono,
                error=error,
                dispositivo=dispositivo,
            ))
    session.add_all(interacciones)
    await session.flush()
