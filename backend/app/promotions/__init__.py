"""Catálogo de promociones vigentes — datos dinámicos (no entrenan el modelo).

Las promociones viven aquí porque cambian mensualmente. El modelo Brain clasifica
la intención (`consulta_promocion`, etc.) y el RAG/catálogo proveen los datos
vigentes. Si las promos cambian: actualizas este archivo, NO reentrenas.
"""
