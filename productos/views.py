from django.db import transaction
from django.db.models import F
from django.shortcuts import render, redirect, get_object_or_404
from .models import Producto, VarianteProducto, Categoria, MovimientoStock
from .forms import ProductoForm, VarianteProductoForm, IngresoStockForm
from django.views.decorators.http import require_POST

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