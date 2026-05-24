"""Guard de acceso al dashboard de marketing.

Solo usuarios con tipo ASESOR o ADMIN pueden consultar estos endpoints.
La identificación se hace por header `X-Usuario-Id` o query param `usuario_id`.
"""
from __future__ import annotations

from fastapi import Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..api.deps import db_session
from ..audit.hash_chain import write_audit
from ..models import Usuario, UsuarioTipo


async def require_asesor_o_admin(
    usuario_id: str | None = Query(None, description="ID del usuario que solicita el acceso"),
    x_usuario_id: str | None = Header(None, alias="X-Usuario-Id"),
    session: AsyncSession = Depends(db_session),
) -> Usuario:
    uid = usuario_id or x_usuario_id
    if not uid:
        raise HTTPException(
            status_code=401,
            detail="Se requiere identificación de usuario (query 'usuario_id' o header 'X-Usuario-Id')",
        )
    res = await session.execute(select(Usuario).where(Usuario.id == uid))
    user = res.scalars().first()
    if not user:
        raise HTTPException(status_code=404, detail=f"Usuario '{uid}' no encontrado")
    if user.tipo not in (UsuarioTipo.ASESOR, UsuarioTipo.ADMIN):
        # Log de intento no autorizado — material para auditoría regulatoria
        await write_audit(
            session,
            accion="ACCESO_MARKETING_DENEGADO",
            payload={"usuario_id": uid, "tipo": user.tipo.value, "motivo": "perfil sin permisos"},
            usuario_id=uid,
        )
        raise HTTPException(
            status_code=403,
            detail="Acceso restringido. Solo personal interno (ASESOR / ADMIN) puede consultar el dashboard de marketing.",
        )
    return user
