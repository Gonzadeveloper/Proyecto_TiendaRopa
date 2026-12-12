from django.urls import path
from . import views

urlpatterns = [
    path("", views.lista_productos, name="lista_productos"),
    path("nuevo/", views.crear_producto, name="crear_producto"),
    path("variantes/nueva/", views.crear_variante, name="crear_variante"),
]
# Le decimos a Django que, cuando coincida esa ruta, ejecute la funcion lista_productos