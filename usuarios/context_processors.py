"""Context processors de la app usuarios.

Un context processor es una función que Django ejecuta en cada request que
renderiza una plantilla. Lo que devuelve (un diccionario) se agrega al contexto
de TODAS las plantillas, sin que cada vista tenga que pasarlo.
Se registra en settings.TEMPLATES['OPTIONS']['context_processors'].
"""

# Vistas de la app productos que pertenecen a la sección "Inventario"
# de la navegación (ver productos/urls.py). El resto de productos es "Productos".
VISTAS_INVENTARIO = {
    'stock_bajo',
    'ingresar_stock',
    'historial_movimientos',
    'ajustar_stock',
}


def navegacion(request):
    """Indica qué sección del menú lateral corresponde a la página actual.

    Devuelve 'seccion_activa' con uno de estos valores:
    'resumen', 'productos', 'inventario', 'ventas' o None.
    """
    match = getattr(request, 'resolver_match', None)
    if match is None:
        # Por ejemplo, una página 404: no hay vista resuelta.
        return {'seccion_activa': None}

    if match.url_name in VISTAS_INVENTARIO:
        seccion = 'inventario'
    else:
        # Módulo de la vista, por ejemplo 'productos.views' -> 'productos'.
        app = match.func.__module__.split('.')[0]
        seccion = app if app in ('productos', 'ventas') else None

    return {'seccion_activa': seccion}
