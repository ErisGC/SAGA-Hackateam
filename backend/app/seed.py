"""Seed de las 3 personas demo del documento de requerimientos (sección 5.3)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .audit.hash_chain import write_audit
from .audit.model_card import build_model_card
from .models import (
    ModelCard,
    NivelExperiencia,
    PerfilTier,
    Producto,
    Usuario,
    UsuarioTipo,
)


PERSONAS = [
    {
        "id": "demo-marta-platinum",
        "tipo": UsuarioTipo.CLIENTE,
        "nombre": "Marta Pérez",
        "telefono": "+573001112233",
        "email": "marta.perez@example.com",
        "perfil_tier": PerfilTier.PLATINUM,
        "ciudad": "Barranquilla",
        "consentimientos": {"habeas_data": True, "analitica": True, "marketing": False},
        "productos": [
            {"tipo": "TARJETA", "numero_enmascarado": "**** **** **** 7823",
             "datos": {"franquicia": "Platinum", "cupo": 18000000}},
            {"tipo": "AHORROS", "numero_enmascarado": "**** 8842",
             "datos": {"saldo": 15000000}},
            {"tipo": "CDT", "numero_enmascarado": "CDT-2025-MAR-0091",
             "datos": {"monto": 20000000, "plazo_dias": 360, "tipo": "SUPERCDT"}},
        ],
    },
    {
        "id": "demo-carlos-clasico",
        "tipo": UsuarioTipo.CLIENTE,
        "nombre": "Carlos Mendoza",
        "telefono": "+573004445566",
        "email": "carlos.mendoza@example.com",
        "perfil_tier": PerfilTier.CLASICO,
        "ciudad": "Soledad",
        "consentimientos": {"habeas_data": True, "analitica": False, "marketing": False},
        "productos": [
            {"tipo": "TARJETA", "numero_enmascarado": "**** **** **** 4501",
             "datos": {"franquicia": "Clásica", "cupo": 1500000}},
            {"tipo": "AHORROS", "numero_enmascarado": "**** 1122",
             "datos": {"saldo": 320000}},
        ],
    },
    {
        "id": "demo-andrea-junior",
        "tipo": UsuarioTipo.ASESOR,
        "nombre": "Andrea Vélez",
        "telefono": "+573007778899",
        "email": "andrea.velez@serfinanza.example",
        "nivel_experiencia": NivelExperiencia.JUNIOR,
        "ciudad": "Barranquilla",
        "consentimientos": {"habeas_data": True, "analitica": True, "marketing": False},
        "productos": [],
    },
    {
        "id": "demo-jose-senior",
        "tipo": UsuarioTipo.ASESOR,
        "nombre": "José Camargo",
        "telefono": "+573002223344",
        "email": "jose.camargo@serfinanza.example",
        "nivel_experiencia": NivelExperiencia.SENIOR,
        "ciudad": "Barranquilla",
        "consentimientos": {"habeas_data": True, "analitica": True, "marketing": False},
        "productos": [],
    },
    {
        "id": "demo-laura-nuevo",
        "tipo": UsuarioTipo.CLIENTE,
        "nombre": "Laura Restrepo",
        "telefono": "+573009990011",
        "email": "laura.restrepo@example.com",
        "perfil_tier": PerfilTier.NUEVO,
        "ciudad": "Cartagena",
        "consentimientos": {"habeas_data": True, "analitica": False, "marketing": False},
        "productos": [],
    },
    {
        "id": "demo-admin-saga",
        "tipo": UsuarioTipo.ADMIN,
        "nombre": "Patricia Salgado",
        "telefono": "+573001000000",
        "email": "patricia.salgado@serfinanza.example",
        "ciudad": "Barranquilla",
        "consentimientos": {"habeas_data": True, "analitica": True, "marketing": True},
        "productos": [],
    },
]


async def seed_demo_personas(session: AsyncSession) -> None:
    for p in PERSONAS:
        existing = await session.execute(select(Usuario).where(Usuario.id == p["id"]))
        if existing.scalars().first():
            continue
        u = Usuario(
            id=p["id"], tipo=p["tipo"], nombre=p["nombre"],
            telefono=p["telefono"], email=p["email"],
            perfil_tier=p.get("perfil_tier"),
            nivel_experiencia=p.get("nivel_experiencia"),
            consentimientos=p["consentimientos"], ciudad=p.get("ciudad"),
        )
        session.add(u)
        await session.flush()
        for prod in p["productos"]:
            session.add(Producto(usuario_id=u.id, tipo=prod["tipo"],
                                  numero_enmascarado=prod["numero_enmascarado"],
                                  datos=prod["datos"]))
    await session.flush()


async def seed_model_card(session: AsyncSession) -> None:
    res = await session.execute(select(ModelCard).limit(1))
    if res.scalars().first():
        return
    card = build_model_card()
    session.add(ModelCard(
        version=card.version, modelo_base=card.modelo_base,
        dataset_conocimiento_version=card.dataset_conocimiento_version,
        metricas=card.metricas, limitaciones=card.limitaciones,
        contacto_responsable=card.contacto_responsable,
    ))


async def seed_audit_genesis(session: AsyncSession) -> None:
    from .models import AuditLog
    res = await session.execute(select(AuditLog).limit(1))
    if res.scalars().first():
        return
    await write_audit(
        session, accion="SISTEMA_INICIALIZADO",
        payload={"version": "0.1.0-hackathon", "mensaje": "Bloque génesis del audit log"},
    )
