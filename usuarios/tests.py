"""Pruebas de autenticación, grupos y permisos por rol (etapas 6 y 7).

Se ejecutan con:   python manage.py test usuarios
Django crea una base de datos TEMPORAL, aplica todas las migraciones (incluida
usuarios/migrations/0001_crear_grupos.py) y la borra al terminar: db.sqlite3
no se toca.
"""
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import Group, Permission, User
from django.http import HttpResponse
from django.test import TestCase, override_settings
from django.urls import get_resolver, include, path

from productos.models import Categoria, MovimientoStock, Producto, VarianteProducto
from ventas.models import Venta

from . import permisos
from .permisos import (
    ADMINISTRADOR, APPS_CONTROLADAS, EMPLEADO, PERMISOS_POR_GRUPO, PERMISOS_POR_VISTA,
)

CLAVE = 'clave-de-prueba-123'


def nombres_de_rutas_controladas():
    """Nombres de las rutas que controla el middleware de permisos.

    Usa los mismos dos criterios que usuarios.middleware.es_vista_controlada:
    la vista está escrita en productos/ventas, o la ruta empieza con
    'productos/' o 'ventas/'. Una ruta sin nombre aparece como None.
    """
    nombres = set()

    def recorrer(patrones, prefijo=''):
        for patron in patrones:
            ruta = prefijo + str(patron.pattern)
            if hasattr(patron, 'url_patterns'):  # un include(): tiene rutas adentro
                recorrer(patron.url_patterns, ruta)
                continue
            modulo = patron.callback.__module__.split('.')[0]
            primer_segmento = ruta.lstrip('^').split('/', 1)[0]
            if modulo in APPS_CONTROLADAS or primer_segmento in APPS_CONTROLADAS:
                nombres.add(patron.name)

    recorrer(get_resolver().url_patterns)
    return nombres


class DatosMixin:
    """Crea datos de ejemplo y un usuario de cada rol."""

    @classmethod
    def setUpTestData(cls):
        cls.categoria = Categoria.objects.create(nombre='Remeras')
        cls.producto = Producto.objects.create(
            nombre='Remera lisa', categoria=cls.categoria,
            precio_compra=Decimal('100'), precio_venta=Decimal('200'),
        )
        cls.variante = VarianteProducto.objects.create(
            producto=cls.producto, codigo='RL-M-N', talle='M', color='Negro', stock=10,
        )
        # Variante sin stock: se puede "eliminar" (archivar).
        cls.variante_vacia = VarianteProducto.objects.create(
            producto=cls.producto, codigo='RL-S-B', talle='S', color='Blanco', stock=0,
        )
        # Categoría sin productos: se puede eliminar.
        cls.categoria_vacia = Categoria.objects.create(nombre='Accesorios')
        cls.venta = Venta.objects.create(medio_pago='efectivo')

        cls.admin = User.objects.create_user('admin1', password=CLAVE)
        cls.admin.groups.add(Group.objects.get(name=ADMINISTRADOR))
        cls.empleado = User.objects.create_user('empleado1', password=CLAVE)
        cls.empleado.groups.add(Group.objects.get(name=EMPLEADO))
        cls.superusuario = User.objects.create_superuser('root', password=CLAVE)
        cls.sin_grupo = User.objects.create_user('nadie', password=CLAVE)

    def entrar(self, usuario):
        self.client.force_login(usuario)


# ---------------------------------------------------------------------------
# 1. Migración y configuración
# ---------------------------------------------------------------------------

class GruposTests(TestCase):

    def test_la_migracion_crea_los_dos_grupos(self):
        self.assertEqual(
            set(Group.objects.values_list('name', flat=True)), {ADMINISTRADOR, EMPLEADO}
        )

    def test_grupos_coinciden_con_permisos_py(self):
        """La migración y usuarios/permisos.py tienen que dar los mismos permisos."""
        for nombre, esperados in PERMISOS_POR_GRUPO.items():
            grupo = Group.objects.get(name=nombre)
            reales = {
                f'{p.content_type.app_label}.{p.codename}' for p in grupo.permissions.all()
            }
            self.assertEqual(reales, set(esperados), nombre)

    def test_ningun_grupo_puede_gestionar_usuarios(self):
        """Sin permisos de la app auth nadie puede crear usuarios ni darse privilegios."""
        self.assertFalse(
            Permission.objects.filter(
                group__name__in=[ADMINISTRADOR, EMPLEADO], content_type__app_label='auth'
            ).exists()
        )

    def test_ningun_grupo_modifica_ni_borra_ventas_o_movimientos(self):
        prohibidos = {
            'ventas.change_venta', 'ventas.delete_venta',
            'ventas.change_detalleventa', 'ventas.delete_detalleventa',
            'productos.change_movimientostock', 'productos.delete_movimientostock',
        }
        for nombre, lista in PERMISOS_POR_GRUPO.items():
            self.assertFalse(prohibidos & set(lista), nombre)

    def test_todas_las_rutas_de_productos_y_ventas_tienen_permiso(self):
        """Si alguien agrega una vista y no la registra, este test falla."""
        rutas = nombres_de_rutas_controladas()
        self.assertEqual(len(rutas), 19)
        self.assertEqual(rutas - set(PERMISOS_POR_VISTA), set())
        self.assertEqual(set(PERMISOS_POR_VISTA) - rutas, set())

    def test_todos_los_permisos_usados_existen(self):
        usados = {p for lista in PERMISOS_POR_VISTA.values() for p in lista}
        for lista in PERMISOS_POR_GRUPO.values():
            usados.update(lista)
        for permiso in usados:
            app_label, codename = permiso.split('.')
            self.assertTrue(
                Permission.objects.filter(
                    content_type__app_label=app_label, codename=codename
                ).exists(),
                permiso,
            )


# ---------------------------------------------------------------------------
# 2. Matriz de acceso (GET): quién puede abrir cada pantalla
# ---------------------------------------------------------------------------

class MatrizDeAccesoTests(DatosMixin, TestCase):

    def pantallas(self):
        """(url, ¿Administrador?, ¿Empleado?) según la matriz aprobada."""
        p, v, c = self.producto.id, self.variante.id, self.categoria.id
        return [
            ('/productos/', True, True),
            ('/productos/nuevo/', True, False),
            (f'/productos/editar/{p}/', True, False),
            (f'/productos/eliminar/{p}/', True, False),
            ('/productos/variantes/nueva/', True, False),
            (f'/productos/variantes/editar/{v}/', True, False),
            (f'/productos/variantes/eliminar/{v}/', True, False),
            ('/productos/categorias/', True, True),
            ('/productos/categorias/nueva/', True, False),
            (f'/productos/categorias/editar/{c}/', True, False),
            (f'/productos/categorias/eliminar/{c}/', True, False),
            ('/productos/stock-bajo/', True, True),
            ('/productos/inventario/ingreso/', True, False),
            ('/productos/inventario/ajuste/', True, False),
            ('/productos/inventario/movimientos/', True, False),
            ('/ventas/', True, True),
            ('/ventas/nueva/', True, True),
            (f'/ventas/{self.venta.id}/', True, True),
        ]

    def test_administrador(self):
        self.entrar(self.admin)
        for url, permitido, _ in self.pantallas():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200 if permitido else 403)

    def test_empleado(self):
        self.entrar(self.empleado)
        for url, _, permitido in self.pantallas():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200 if permitido else 403)

    def test_superusuario_entra_a_todo(self):
        self.entrar(self.superusuario)
        for url, _, _ in self.pantallas():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_usuario_sin_grupo_no_entra_a_nada(self):
        self.entrar(self.sin_grupo)
        for url, _, _ in self.pantallas():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_sin_sesion_redirige_al_login(self):
        """LoginRequiredMiddleware sigue actuando antes que el de permisos."""
        for url, _, _ in self.pantallas():
            with self.subTest(url=url):
                respuesta = self.client.get(url)
                self.assertEqual(respuesta.status_code, 302)
                self.assertTrue(respuesta.url.startswith('/login/?next='))

    def test_pagina_403(self):
        self.entrar(self.empleado)
        respuesta = self.client.get('/productos/nuevo/')
        self.assertEqual(respuesta.status_code, 403)
        self.assertTemplateUsed(respuesta, '403.html')
        self.assertTemplateUsed(respuesta, 'base.html')
        self.assertContains(respuesta, 'No tenés permiso', status_code=403)

    def test_vista_sin_permiso_configurado_queda_bloqueada(self):
        """Si una vista no está en PERMISOS_POR_VISTA, solo entra el superusuario."""
        sin_stock_bajo = {k: v for k, v in PERMISOS_POR_VISTA.items() if k != 'stock_bajo'}
        with mock.patch.dict(permisos.PERMISOS_POR_VISTA, clear=True, values=sin_stock_bajo):
            self.entrar(self.admin)
            self.assertEqual(self.client.get('/productos/stock-bajo/').status_code, 403)
            self.entrar(self.superusuario)
            self.assertEqual(self.client.get('/productos/stock-bajo/').status_code, 200)


# ---------------------------------------------------------------------------
# 2b. Refuerzo: rutas bajo /productos/ o /ventas/ con vistas de otro módulo
# ---------------------------------------------------------------------------

def vista_de_otro_modulo(request):
    """Vista escrita FUERA de productos y ventas (su módulo es usuarios.tests).

    Simula una vista futura, por ejemplo una vista genérica de Django, que
    alguien cuelgue bajo /productos/ o /ventas/.
    """
    return HttpResponse('contenido de la vista')


class UrlsDePrueba:
    """Rutas usadas SOLO en estos tests (no cambia config/urls.py).

    Tiene las mismas rutas reales del proyecto (para que base.html y la
    página 403 funcionen) y agrega rutas nuevas con vista_de_otro_modulo.
    """
    urlpatterns = [
        path('productos/externa/', vista_de_otro_modulo, name='externa_productos'),
        path('ventas/externa/', vista_de_otro_modulo, name='externa_ventas'),
        path('productos/sin-nombre/', vista_de_otro_modulo),
        path('otra-seccion/', vista_de_otro_modulo, name='otra_seccion'),
        path('productos/', include('productos.urls')),
        path('ventas/', include('ventas.urls')),
        path('', include('usuarios.urls')),
    ]


@override_settings(ROOT_URLCONF=UrlsDePrueba)
class RefuerzoMiddlewareTests(DatosMixin, TestCase):

    rutas_externas = ('/productos/externa/', '/ventas/externa/', '/productos/sin-nombre/')

    def test_rutas_externas_bloqueadas_para_administrador_y_empleado(self):
        """No están en PERMISOS_POR_VISTA: se bloquean aunque la vista sea de otro módulo."""
        for usuario in (self.admin, self.empleado, self.sin_grupo):
            self.entrar(usuario)
            for url in self.rutas_externas:
                with self.subTest(usuario=usuario.username, url=url):
                    self.assertEqual(self.client.get(url).status_code, 403)
                    self.assertEqual(self.client.post(url).status_code, 403)

    def test_superusuario_entra_a_las_rutas_externas(self):
        self.entrar(self.superusuario)
        for url in self.rutas_externas:
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), 'contenido de la vista')

    def test_ruta_externa_con_permiso_configurado_respeta_la_matriz(self):
        """Si se la registra en PERMISOS_POR_VISTA, se aplican los permisos normales."""
        with mock.patch.dict(permisos.PERMISOS_POR_VISTA,
                             {'externa_productos': ['productos.add_producto']}):
            self.entrar(self.admin)       # tiene add_producto
            self.assertEqual(self.client.get('/productos/externa/').status_code, 200)
            self.entrar(self.empleado)    # no lo tiene
            self.assertEqual(self.client.get('/productos/externa/').status_code, 403)

    def test_rutas_fuera_de_productos_y_ventas_no_se_controlan(self):
        """La misma vista en otra dirección no la toca el middleware de permisos."""
        self.entrar(self.sin_grupo)
        self.assertContains(self.client.get('/otra-seccion/'), 'contenido de la vista')

    def test_sin_sesion_sigue_redirigiendo_al_login(self):
        for url in self.rutas_externas:
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 302)
                self.assertTrue(r.url.startswith('/login/?next='))

    def test_login_y_logout_siguen_funcionando(self):
        self.assertEqual(self.client.get('/login/').status_code, 200)
        r = self.client.post('/login/', {'username': 'empleado1', 'password': CLAVE})
        self.assertEqual(r.status_code, 302)
        r = self.client.post('/logout/')
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.url, '/login/')

    def test_las_vistas_reales_siguen_igual(self):
        """Con las rutas de prueba, las vistas reales mantienen la matriz."""
        self.entrar(self.empleado)
        self.assertEqual(self.client.get('/productos/').status_code, 200)
        self.assertEqual(self.client.get('/productos/nuevo/').status_code, 403)
        self.assertEqual(self.client.get('/ventas/nueva/').status_code, 200)


# ---------------------------------------------------------------------------
# 3. El empleado NO puede ejecutar acciones prohibidas (POST directo)
# ---------------------------------------------------------------------------

class EmpleadoPostProhibidoTests(DatosMixin, TestCase):

    def setUp(self):
        self.entrar(self.empleado)

    def test_posts_prohibidos_no_cambian_nada(self):
        p, v, c = self.producto.id, self.variante.id, self.categoria_vacia.id
        intentos = [
            ('/productos/nuevo/', {'nombre': 'Pirata', 'categoria': self.categoria.id,
                                   'precio_compra': '1', 'precio_venta': '2', 'activo': 'on'}),
            (f'/productos/editar/{p}/', {'nombre': 'Cambiado', 'categoria': self.categoria.id,
                                         'precio_compra': '1', 'precio_venta': '2'}),
            (f'/productos/estado/{p}/', {}),
            (f'/productos/eliminar/{p}/', {}),
            ('/productos/variantes/nueva/', {'producto': p, 'codigo': 'X1', 'talle': 'L', 'color': 'Rojo'}),
            (f'/productos/variantes/editar/{v}/', {'producto': p, 'codigo': 'RL-M-N', 'talle': 'XL', 'color': 'Negro'}),
            (f'/productos/variantes/eliminar/{self.variante_vacia.id}/', {}),
            ('/productos/categorias/nueva/', {'nombre': 'Pirata'}),
            (f'/productos/categorias/editar/{c}/', {'nombre': 'Cambiada'}),
            (f'/productos/categorias/eliminar/{c}/', {}),
            ('/productos/inventario/ingreso/', {'variante': v, 'cantidad': 5, 'observacion': 'x'}),
            ('/productos/inventario/ajuste/', {'variante': v, 'stock_real': 0, 'motivo': 'x'}),
        ]
        for url, datos in intentos:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, datos).status_code, 403)

        # Nada cambió en la base de datos.
        self.producto.refresh_from_db()
        self.variante.refresh_from_db()
        self.variante_vacia.refresh_from_db()
        self.assertEqual(self.producto.nombre, 'Remera lisa')
        self.assertTrue(self.producto.activo)
        self.assertEqual(self.variante.stock, 10)
        self.assertEqual(self.variante.talle, 'M')
        self.assertFalse(self.variante_vacia.archivada)
        self.assertEqual(Producto.objects.count(), 1)
        self.assertEqual(VarianteProducto.objects.count(), 2)
        self.assertEqual(Categoria.objects.count(), 2)
        self.assertTrue(Categoria.objects.filter(nombre='Accesorios').exists())
        self.assertEqual(MovimientoStock.objects.count(), 0)


# ---------------------------------------------------------------------------
# 4. Operaciones permitidas que realmente funcionan
# ---------------------------------------------------------------------------

def datos_venta(variante_id, cantidad):
    return {
        'medio_pago': 'efectivo',
        'detalles-TOTAL_FORMS': '1', 'detalles-INITIAL_FORMS': '0',
        'detalles-MIN_NUM_FORMS': '0', 'detalles-MAX_NUM_FORMS': '1000',
        'detalles-0-variante': variante_id, 'detalles-0-cantidad': cantidad,
    }


class OperacionesPermitidasTests(DatosMixin, TestCase):

    def test_administrador_gestiona_productos_categorias_e_inventario(self):
        self.entrar(self.admin)
        cat, p, v = self.categoria.id, self.producto.id, self.variante.id

        r = self.client.post('/productos/nuevo/', {'nombre': 'Buzo', 'categoria': cat,
                                                   'precio_compra': '300', 'precio_venta': '600',
                                                   'activo': 'on'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Producto.objects.filter(nombre='Buzo').exists())

        self.assertEqual(self.client.post(f'/productos/estado/{p}/').status_code, 302)
        self.producto.refresh_from_db()
        self.assertFalse(self.producto.activo)
        self.client.post(f'/productos/estado/{p}/')  # se vuelve a activar

        r = self.client.post('/productos/variantes/nueva/', {'producto': p, 'codigo': 'RL-L-R',
                                                             'talle': 'L', 'color': 'Rojo'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(VarianteProducto.objects.filter(codigo='RL-L-R').exists())

        r = self.client.post(f'/productos/variantes/eliminar/{self.variante_vacia.id}/')
        self.assertEqual(r.status_code, 302)
        self.variante_vacia.refresh_from_db()
        self.assertTrue(self.variante_vacia.archivada)

        r = self.client.post('/productos/categorias/nueva/', {'nombre': 'Pantalones'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Categoria.objects.filter(nombre='Pantalones').exists())

        r = self.client.post(f'/productos/categorias/eliminar/{self.categoria_vacia.id}/')
        self.assertEqual(r.status_code, 302)
        self.assertFalse(Categoria.objects.filter(nombre='Accesorios').exists())

        r = self.client.post('/productos/inventario/ingreso/', {'variante': v, 'cantidad': 5,
                                                                'observacion': 'Compra'})
        self.assertEqual(r.status_code, 302)
        self.variante.refresh_from_db()
        self.assertEqual(self.variante.stock, 15)

        r = self.client.post('/productos/inventario/ajuste/', {'variante': v, 'stock_real': 12,
                                                               'motivo': 'Conteo'})
        self.assertEqual(r.status_code, 302)
        self.variante.refresh_from_db()
        self.assertEqual(self.variante.stock, 12)
        # Los dos movimientos quedaron registrados a nombre del administrador.
        self.assertEqual(MovimientoStock.objects.filter(usuario=self.admin).count(), 2)

        self.assertEqual(self.client.get('/productos/inventario/movimientos/').status_code, 200)

    def test_administrador_edita_producto(self):
        self.entrar(self.admin)
        otra_categoria = Categoria.objects.create(nombre='Buzos')
        r = self.client.post(f'/productos/editar/{self.producto.id}/', {
            'nombre': 'Remera estampada', 'descripcion': 'Algodón peinado',
            'categoria': otra_categoria.id, 'precio_compra': '150.00',
            'precio_venta': '320.50',
            # 'activo' no se envía: un checkbox sin marcar = False.
        })
        self.assertRedirects(r, '/productos/')
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.nombre, 'Remera estampada')
        self.assertEqual(self.producto.descripcion, 'Algodón peinado')
        self.assertEqual(self.producto.categoria, otra_categoria)
        self.assertEqual(self.producto.precio_compra, Decimal('150.00'))
        self.assertEqual(self.producto.precio_venta, Decimal('320.50'))
        self.assertFalse(self.producto.activo)
        # Editar no crea otro producto ni toca sus variantes.
        self.assertEqual(Producto.objects.count(), 1)
        self.assertEqual(self.producto.varianteproducto_set.count(), 2)

    def test_administrador_elimina_producto(self):
        self.entrar(self.admin)
        sin_variantes = Producto.objects.create(
            nombre='Gorra', categoria=self.categoria,
            precio_compra=Decimal('50'), precio_venta=Decimal('90'),
        )
        r = self.client.post(f'/productos/eliminar/{sin_variantes.id}/')
        self.assertRedirects(r, '/productos/')
        self.assertFalse(Producto.objects.filter(id=sin_variantes.id).exists())
        # El otro producto sigue estando.
        self.assertTrue(Producto.objects.filter(id=self.producto.id).exists())

    def test_administrador_no_elimina_producto_con_variantes(self):
        """La regla de negocio de la vista se mantiene: con variantes no se borra."""
        self.entrar(self.admin)
        r = self.client.post(f'/productos/eliminar/{self.producto.id}/')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'No se puede eliminar este producto')
        self.assertTrue(Producto.objects.filter(id=self.producto.id).exists())

    def test_administrador_edita_variante(self):
        self.entrar(self.admin)
        r = self.client.post(f'/productos/variantes/editar/{self.variante.id}/', {
            'producto': self.producto.id, 'codigo': 'RL-L-A', 'talle': 'L', 'color': 'Azul',
        })
        self.assertRedirects(r, '/productos/')
        self.variante.refresh_from_db()
        self.assertEqual(self.variante.codigo, 'RL-L-A')
        self.assertEqual(self.variante.talle, 'L')
        self.assertEqual(self.variante.color, 'Azul')
        # El stock no está en el formulario: editar la variante no lo cambia.
        self.assertEqual(self.variante.stock, 10)
        self.assertFalse(self.variante.archivada)
        self.assertEqual(VarianteProducto.objects.count(), 2)

    def test_administrador_edita_categoria(self):
        self.entrar(self.admin)
        r = self.client.post(f'/productos/categorias/editar/{self.categoria.id}/', {
            'nombre': 'Remeras y musculosas', 'descripcion': 'Prendas de verano',
        })
        self.assertRedirects(r, '/productos/categorias/')
        self.categoria.refresh_from_db()
        self.assertEqual(self.categoria.nombre, 'Remeras y musculosas')
        self.assertEqual(self.categoria.descripcion, 'Prendas de verano')
        # El producto sigue en la misma categoría (ahora con el nombre nuevo).
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.categoria, self.categoria)
        self.assertEqual(Categoria.objects.count(), 2)

    def test_administrador_registra_venta(self):
        self.entrar(self.admin)
        r = self.client.post('/ventas/nueva/', datos_venta(self.variante.id, 2))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Venta.objects.filter(usuario=self.admin).exists())

    def test_empleado_registra_venta_y_ve_todas(self):
        self.entrar(self.empleado)
        r = self.client.post('/ventas/nueva/', datos_venta(self.variante.id, 3))
        self.assertEqual(r.status_code, 302)
        venta = Venta.objects.get(usuario=self.empleado)
        self.variante.refresh_from_db()
        self.assertEqual(self.variante.stock, 7)
        # Historial completo: ve su venta y también la que no registró él.
        historial = self.client.get('/ventas/')
        self.assertEqual(set(historial.context['ventas']), {venta, self.venta})
        self.assertEqual(self.client.get(f'/ventas/{self.venta.id}/').status_code, 200)


# ---------------------------------------------------------------------------
# 5. Menú lateral y rol visible
# ---------------------------------------------------------------------------

class MenuTests(DatosMixin, TestCase):

    def test_menu_del_empleado(self):
        self.entrar(self.empleado)
        html = self.client.get('/productos/').content.decode()
        # Inventario del menú lleva a Stock bajo (no al historial de movimientos).
        self.assertIn('class="nav-link" href="/productos/stock-bajo/"', html)
        self.assertNotIn('class="nav-link" href="/productos/inventario/movimientos/"', html)
        self.assertIn('href="/ventas/"', html)
        self.assertIn('<small>Empleado</small>', html)

    def test_menu_del_administrador(self):
        self.entrar(self.admin)
        html = self.client.get('/productos/').content.decode()
        self.assertIn('class="nav-link" href="/productos/inventario/movimientos/"', html)
        self.assertIn('<small>Administrador</small>', html)

    def test_rol_del_superusuario(self):
        self.entrar(self.superusuario)
        self.assertContains(self.client.get('/productos/'), '<small>Superusuario</small>')


# ---------------------------------------------------------------------------
# 6. Login, logout y Django Admin siguen funcionando
# ---------------------------------------------------------------------------

class AutenticacionYAdminTests(DatosMixin, TestCase):

    def test_login_y_logout(self):
        self.assertEqual(self.client.get('/login/').status_code, 200)
        r = self.client.post('/login/', {'username': 'empleado1', 'password': CLAVE})
        self.assertRedirects(r, '/productos/')
        self.assertEqual(self.client.get('/logout/').status_code, 405)
        self.assertRedirects(self.client.post('/logout/'), '/login/', fetch_redirect_response=False)
        self.assertEqual(self.client.get('/productos/').status_code, 302)

    def test_login_del_administrador_y_del_superusuario(self):
        for usuario in ('admin1', 'root'):
            with self.subTest(usuario=usuario):
                r = self.client.post('/login/', {'username': usuario, 'password': CLAVE})
                self.assertRedirects(r, '/productos/')
                self.client.post('/logout/')

    def test_admin_de_django(self):
        # Sin sesión: el Admin manda a su propio login.
        r = self.client.get('/admin/')
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.url.startswith('/admin/login/'))
        self.assertEqual(self.client.get('/admin/login/').status_code, 200)
        # Empleado y administrador comunes no son staff: no entran al Admin.
        for usuario in (self.empleado, self.admin):
            self.entrar(usuario)
            self.assertTrue(self.client.get('/admin/').url.startswith('/admin/login/'))
        # El superusuario entra al Admin y a la gestión de usuarios.
        self.entrar(self.superusuario)
        self.assertEqual(self.client.get('/admin/').status_code, 200)
        self.assertEqual(self.client.get('/admin/auth/user/').status_code, 200)
        self.assertEqual(self.client.get('/admin/auth/group/').status_code, 200)

    def test_administrador_staff_no_puede_gestionar_usuarios(self):
        """Aunque se le diera acceso al Admin (is_staff), no puede tocar usuarios."""
        self.admin.is_staff = True
        self.admin.save()
        self.entrar(self.admin)
        self.assertEqual(self.client.get('/admin/').status_code, 200)
        self.assertEqual(self.client.get('/admin/auth/user/').status_code, 403)
        self.assertEqual(self.client.get(f'/admin/auth/user/{self.admin.id}/change/').status_code, 403)
        self.assertEqual(self.client.get('/admin/auth/group/').status_code, 403)
