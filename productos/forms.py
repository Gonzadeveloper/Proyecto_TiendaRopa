from django import forms
from .models import Producto
from .models import VarianteProducto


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



class VarianteProductoForm(forms.ModelForm):
    class Meta:
        model = VarianteProducto

        fields = [
            "producto",
            "codigo",
            "talle",
            "color",
            "stock"
        ]