from django.db import transaction
from django.db.models import F
from django.shortcuts import render, redirect, get_object_or_404
from .models import Producto, VarianteProducto, Categoria, MovimientoStock
from .forms import ProductoForm, VarianteProductoForm, IngresoStockForm, AjusteStockForm, CategoriaForm
from django.views.decorators.http import require_POST
from django.db.models.deletion import ProtectedError
from django.contrib import messages

# Render nos permite generar una respuesta HTML utilizando un template

def lista_productos(request):

    productos = Producto.objects.all()

    categorias = Categoria.objects.all()

    # Obtenemos los filtros enviados desde el HTML
    busqueda = request.GET.get("buscar", "").strip()
    categoria_id = request.GET.get("categoria", "")
    estado = request.GET.get("estado", "")

    # Filtrar por nombre
    if busqueda:
        productos = productos.filter(nombre__icontains=busqueda)

    # Filtrar por categoría
    categoria_seleccionada = None

    if categoria_id.isdigit():
        categoria_seleccionada = int(categoria_id)
        productos = productos.filter(
            categoria_id=categoria_seleccionada
        )

    # Filtrar por estado
    if estado == "activo":
        productos = productos.filter(activo=True)

    elif estado == "inactivo":
        productos = productos.filter(activo=False)

    return render(request, "productos/lista_productos.html", {
        "productos": productos,
        "categorias": categorias,
        "busqueda": busqueda,
        "categoria_seleccionada": categoria_seleccionada,
        "estado": estado
    })

def crear_producto(request):

    if request.method == "POST":
        formulario = ProductoForm(request.POST)

        if formulario.is_valid():
            formulario.save()

            return redirect("lista_productos")

    else:
        formulario = ProductoForm()

    return render(request, "productos/crear_producto.html", {
        "formulario": formulario
    })

def crear_variante(request):

    if request.method == "POST":
        formulario = VarianteProductoForm(request.POST)

        if formulario.is_valid():
            formulario.save()
            return redirect("lista_productos")

    else:
        producto_id = request.GET.get("producto")

        formulario = VarianteProductoForm(
            initial={"producto": producto_id}
        )

    return render(request, "productos/crear_variante.html", {
        "formulario": formulario
    })

def editar_producto(request, id):

    producto = get_object_or_404(Producto, id=id)

    if request.method == "POST":
        formulario = ProductoForm(request.POST, instance=producto)

        if formulario.is_valid():
            formulario.save()
            return redirect("lista_productos")

    else:
        formulario = ProductoForm(instance=producto)

    return render(request, "productos/crear_producto.html", {
        "formulario": formulario
    })

def editar_variante(request, id):

    variante = get_object_or_404(VarianteProducto, id=id)

    if request.method == "POST":
        formulario = VarianteProductoForm(request.POST, instance=variante)

        if formulario.is_valid():
            formulario.save()
            return redirect("lista_productos")

    else:
        formulario = VarianteProductoForm(instance=variante)

    return render(request, "productos/crear_variante.html", {
        "formulario": formulario,
        "modo_edicion": True
    })

@require_POST
def cambiar_estado_producto(request, id):

    producto = get_object_or_404(Producto, id=id)

    producto.activo = not producto.activo

    producto.save(update_fields=["activo"])

    return redirect("lista_productos")

def stock_bajo(request):

    variantes = VarianteProducto.objects.filter(
        stock__lte=5,
        producto__activo=True
    ).order_by("stock")

    return render(request, "productos/stock_bajo.html", {
        "variantes": variantes
    })

def ingresar_stock(request):

    if request.method == "POST":

        formulario = IngresoStockForm(request.POST)

        if formulario.is_valid():

            with transaction.atomic():

                movimiento = formulario.save(commit=False)

                movimiento.tipo = MovimientoStock.Tipo.ENTRADA

                if request.user.is_authenticated:
                    movimiento.usuario = request.user

                VarianteProducto.objects.filter(
                    id=movimiento.variante_id
                ).update(
                    stock=F("stock") + movimiento.cantidad
                )

                movimiento.save()

            return redirect("lista_productos")

    else:
        formulario = IngresoStockForm()

    return render(request, "productos/ingresar_stock.html", {
        "formulario": formulario
    })

def historial_movimientos(request):

    movimientos = MovimientoStock.objects.select_related(
        "variante__producto",
        "usuario"
    ).order_by("-fecha", "-id")

    return render(request, "productos/historial_movimientos.html", {
        "movimientos": movimientos
    })

def ajustar_stock(request):

    if request.method == "POST":
        formulario = AjusteStockForm(request.POST)

        if formulario.is_valid():

            variante = formulario.cleaned_data["variante"]
            stock_real = formulario.cleaned_data["stock_real"]
            motivo = formulario.cleaned_data["motivo"]

            with transaction.atomic():

                stock_anterior = VarianteProducto.objects.get(
                    pk=variante.pk
                ).stock

                diferencia = stock_real - stock_anterior

                if diferencia == 0:
                    formulario.add_error(
                        "stock_real",
                        "El stock ya coincide con la cantidad indicada."
                    )

                else:
                    actualizado = VarianteProducto.objects.filter(
                        pk=variante.pk,
                        stock=stock_anterior
                    ).update(stock=stock_real)

                    if not actualizado:
                        formulario.add_error(
                            None,
                            "El stock cambió. Volvé a intentar el ajuste."
                        )

                    else:
                        MovimientoStock.objects.create(
                            variante=variante,
                            tipo=MovimientoStock.Tipo.AJUSTE,
                            cantidad=abs(diferencia),
                            usuario=request.user if request.user.is_authenticated else None,
                            observacion=(
                                f"{motivo}. "
                                f"Stock anterior: {stock_anterior}. "
                                f"Stock nuevo: {stock_real}. "
                                f"Diferencia: {diferencia:+d}"
                            )
                        )

                        return redirect("historial_movimientos")

    else:
        formulario = AjusteStockForm()

    return render(request, "productos/ajustar_stock.html", {
        "formulario": formulario
    })

def lista_categorias(request):

    categorias = Categoria.objects.all().order_by("nombre")

    return render(request, "productos/lista_categorias.html", {
        "categorias": categorias
    })

def crear_categoria(request):

    if request.method == "POST":

        formulario = CategoriaForm(request.POST)

        if formulario.is_valid():
            formulario.save()
            return redirect("lista_categorias")

    else:
        formulario = CategoriaForm()

    return render(request, "productos/form_categoria.html", {
        "formulario": formulario,
        "titulo": "Agregar categoría"
    })

def editar_categoria(request, id):

    categoria = get_object_or_404(Categoria, id=id)

    if request.method == "POST":

        formulario = CategoriaForm(request.POST, instance=categoria)

        if formulario.is_valid():
            formulario.save()
            return redirect("lista_categorias")

    else:
        formulario = CategoriaForm(instance=categoria)

    return render(request, "productos/form_categoria.html", {
        "formulario": formulario,
        "titulo": "Editar categoría"
    })

def eliminar_categoria(request, id):

    categoria = get_object_or_404(Categoria, id=id)

    cantidad_productos = Producto.objects.filter(
        categoria=categoria
    ).count()

    if request.method == "POST":

        if cantidad_productos > 0:

            messages.error(
                request,
                "No se puede eliminar la categoría porque tiene productos asociados."
            )

        else:
            try:
                categoria.delete()

                messages.success(
                    request,
                    "Categoría eliminada correctamente."
                )

            except ProtectedError:
                messages.error(
                    request,
                    "La categoría está protegida por registros relacionados."
                )

        return redirect("lista_categorias")

    return render(request, "productos/eliminar_categoria.html", {
        "categoria": categoria,
        "cantidad_productos": cantidad_productos
    })

def eliminar_producto(request, id):

    producto = get_object_or_404(Producto, id=id)

    if request.method == "POST":

        try:
            producto.delete()

            return redirect("lista_productos")

        except ProtectedError:
            return render(request, "productos/eliminar_producto.html", {
                "producto": producto,
                "error": "No se puede eliminar este producto porque tiene registros relacionados."
            })

    return render(request, "productos/eliminar_producto.html", {
        "producto": producto
    })