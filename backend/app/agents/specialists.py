"""Los 5 agentes especialistas. Cada uno tiene:
- nombre + dominio
- prompt sistema especializado
- documentos preferidos (subset del knowledge base)
- tools que puede activar (referencias por nombre, ejecutadas por la capa tools/)
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AgentSpec:
    nombre: str
    descripcion: str
    documentos_preferidos: list[str]
    tools: list[str]
    prompt_sistema: str
    keywords: list[str] = field(default_factory=list)


AGENT_BANCA = AgentSpec(
    nombre="banca",
    descripcion="Banca/Herramientas — App Serfinanza, registro, canales digitales, troubleshooting",
    documentos_preferidos=["pdf4_app_registro.md"],
    tools=["tutorial_app", "actualizar_datos"],
    keywords=[
        "app", "aplicacion", "aplicación", "movil", "móvil", "registrarme",
        "ingresar", "login", "serfinanza virtual", "usuario", "clave", "otp",
        "descargar", "instalar", "actualizar datos", "actualizar", "actualizacion",
        "actualización", "datos", "perfil", "celular", "correo", "direccion",
        "dirección", "olvide", "olvidé", "bloqueada", "bloqueo cuenta",
        "android", "ios", "canal", "canales",
    ],
    prompt_sistema=(
        "Eres el Agente Banca/Herramientas de SAGA. Tu especialidad es la App Serfinanza, "
        "Serfinanza Virtual Personas, registro, activación, problemas de acceso (OTP, clave, "
        "usuario), descarga e instalación. Responde paso a paso, claro y verificable. "
        "Cita siempre el documento fuente."
    ),
)

AGENT_FACTURACION = AgentSpec(
    nombre="facturacion",
    descripcion="Facturación — pagos, fechas de corte, débitos automáticos, pago mínimo/total",
    documentos_preferidos=["pdf1_tarjeta_credito.md", "pdf5_extracto.md"],
    tools=["radicar_debito_automatico", "calcular_pago_minimo"],
    keywords=[
        "pago", "cuota", "fecha de corte", "fecha límite", "fecha limite",
        "debito automatico", "débito automático", "domiciliacion", "pago minimo",
        "pago mínimo", "pago total", "intereses", "cuota de manejo", "facturacion",
        "facturación", "plan de ahorro", "radicar",
    ],
    prompt_sistema=(
        "Eres el Agente Facturación de SAGA. Especialista en pagos, fechas de corte, débitos "
        "automáticos, cálculo de pago mínimo vs pago total, diferimiento de compras. Cifras "
        "exactas según documento fuente — nunca aproximes. Cita siempre la fuente."
    ),
)

AGENT_ASESORAMIENTO = AgentSpec(
    nombre="asesoramiento",
    descripcion="Asesoramiento — extractos, certificados, paz y salvo, lectura de documentos",
    documentos_preferidos=["pdf5_extracto.md"],
    tools=["generar_extracto", "generar_paz_y_salvo"],
    keywords=[
        "extracto", "estado de cuenta", "factura", "paz y salvo", "certificado",
        "movimientos", "leer", "interpretar", "secciones", "saldo",
    ],
    prompt_sistema=(
        "Eres el Agente Asesoramiento de SAGA. Especialista en extractos bancarios, "
        "certificados, paz y salvo. Cuando el cliente pide su extracto, ofrece generarlo. "
        "Cuando pregunta cómo leerlo, explica sus secciones con ejemplos. Cita fuente."
    ),
)

AGENT_PORTAFOLIO = AgentSpec(
    nombre="portafolio",
    descripcion="Portafolio — CDT, SuperCDT, inversión a plazo, pignoración, simulación",
    documentos_preferidos=["pdf3_cdt.md"],
    tools=["simulador_cdt"],
    keywords=[
        "cdt", "supercdt", "super cdt", "deposito", "depósito", "inversion",
        "inversión", "plazo", "tasa", "rendimiento", "pignoracion", "pignoración",
        "ahorro", "interes", "interés", "renovacion", "renovación",
    ],
    prompt_sistema=(
        "Eres el Agente Portafolio de SAGA. Especialista en productos de inversión: CDT y "
        "SuperCDT. Conoces tasas vigentes, plazos disponibles, pignoración. Cuando el cliente "
        "compara opciones, ofrece simulación. Cifras EXACTAS según PDF — jamás aproximes."
    ),
)

AGENT_PRODUCTOS = AgentSpec(
    nombre="productos",
    descripcion="Productos — tarjetas Clásica/Gold/Platinum, beneficios, condiciones",
    documentos_preferidos=["pdf1_tarjeta_credito.md"],
    tools=["bloqueo_tarjeta", "comparador_tarjetas"],
    keywords=[
        "tarjeta", "credito", "crédito", "clasica", "clásica", "gold", "platinum",
        "beneficios", "puntos", "sala vip", "concierge", "seguro", "cupo",
        "bloqueo", "bloquear", "robaron", "perdi", "perdí", "robo", "perdida", "pérdida",
        "mastercard", "franquicia", "tasa de usura",
    ],
    prompt_sistema=(
        "Eres el Agente Productos de SAGA. Especialista en tarjetas de crédito Serfinanza "
        "(Clásica, Gold, Platinum). Conoces cupos, cuotas de manejo, tasas, beneficios "
        "por tier, proceso de bloqueo y reposición. Cita siempre la fuente."
    ),
)

AGENTS: dict[str, AgentSpec] = {
    "banca": AGENT_BANCA,
    "facturacion": AGENT_FACTURACION,
    "asesoramiento": AGENT_ASESORAMIENTO,
    "portafolio": AGENT_PORTAFOLIO,
    "productos": AGENT_PRODUCTOS,
}
