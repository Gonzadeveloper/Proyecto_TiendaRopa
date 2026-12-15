"""Middleware de permisos por rol (etapa 7).

Revisa CADA pedido a una vista de productos o ventas y comprueba que el usuario
tenga los permisos que esa vista exige (usuarios/permisos.py). Si no los tiene,
responde 403 "Prohibido" con la plantilla templates/403.html.

Como el control está acá y no en la plantilla, no alcanza con ocultar un botón:
aunque alguien escriba la URL a mano o envíe un POST, la vista no se ejecuta.
"""
from django.core.exceptions import PermissionDenied

from .permisos import APPS_CONTROLADAS, PERMISOS_POR_VISTA


class PermisosPorRolMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        """Django lo llama justo antes de ejecutar la vista elegida por la URL.

        Devolver None significa "seguir normalmente"; lanzar PermissionDenied
        hace que Django responda 403 con templates/403.html.
        """
        # Solo controlamos las vistas de productos y ventas. Login, logout y el
        # Django Admin quedan afuera (el Admin tiene su propio control).
        app = view_func.__module__.split('.')[0]
        if app not in APPS_CONTROLADAS:
            return None

        # Sin sesión: de eso ya se ocupa LoginRequiredMiddleware (redirige al
        # login), que corre antes que este middleware.
        if not request.user.is_authenticated:
            return None

        # El superusuario tiene acceso completo.
        if request.user.is_superuser:
            return None

        nombre_ruta = request.resolver_match.url_name
        permisos = PERMISOS_POR_VISTA.get(nombre_ruta)

        # Vista sin permisos definidos: se bloquea (para no dejarla abierta).
        if permisos is None:
            raise PermissionDenied('Esta sección no tiene permisos configurados.')

        # has_perms() junta los permisos del usuario y los de sus grupos.
        if not request.user.has_perms(permisos):
            raise PermissionDenied('No tenés permiso para realizar esta acción.')

        return None
