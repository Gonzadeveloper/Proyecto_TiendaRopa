from django.urls import path
from . import views

urlpatterns = [
    path("", views.lista_productos, name="lista_productos"),
    path("nuevo/", views.crear_producto, name="crear_producto"),
    path("variantes/nueva/", views.crear_variante, name="crear_variante"),
    path("editar/<int:id>/", views.editar_producto, name="editar_producto"),
    path("variantes/editar/<int:id>/", views.editar_variante, name="editar_variante"),
    path("estado/<int:id>/", views.cambiar_estado_producto, name="cambiar_estado_producto"),
    path("stock-bajo/", views.stock_bajo, name="stock_bajo"),
    path("inventario/ingreso/", views.ingresar_stock, name="ingresar_stock"),
]
# Le decimos a Django que, cuando coincida esa ruta, ejecute la funcion lista_productos