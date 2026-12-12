from django import forms
from .models import Producto, VarianteProducto, MovimientoStock


# Formulario para crear y editar productos
class ProductoForm(forms.ModelForm):

    class Meta:
        model = Producto

        fields = [
            "nombre",
            "descripcion",
            "categoria",
            "precio_compra",
            "precio_venta",
            "activo"
        ]


# Formulario para crear y editar variantes
class VarianteProductoForm(forms.ModelForm):

    class Meta:
        model = VarianteProducto

        fields = [
            "producto",
            "codigo",
            "talle",
            "color"
        ]


# Formulario para registrar ingresos de mercadería
class IngresoStockForm(forms.ModelForm):

    class Meta:
        model = MovimientoStock

        fields = [
            "variante",
            "cantidad",
            "observacion"
        ]