"""5 herramientas mock que el Trust Layer ejecuta tras confirmación."""
from .extracto import generar_extracto_pdf
from .debito_automatico import radicar_debito_automatico
from .bloqueo_tarjeta import bloquear_tarjeta
from .paz_y_salvo import generar_paz_y_salvo_pdf
from .simulador_cdt import simular_cdt

REGISTRY = {
    "generar_extracto": generar_extracto_pdf,
    "radicar_debito_automatico": radicar_debito_automatico,
    "bloqueo_tarjeta": bloquear_tarjeta,
    "paz_y_salvo": generar_paz_y_salvo_pdf,
    "simulador_cdt": simular_cdt,
}
