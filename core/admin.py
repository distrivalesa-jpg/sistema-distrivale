from django.contrib import admin
from .models import Producto, Cliente, Venta, DetalleVenta, Cotizacion, DetalleCotizacion, Vendedor, Abono, TasasCambio

class DetalleVentaInline(admin.TabularInline):
    model = DetalleVenta
    extra = 1

class VentaAdmin(admin.ModelAdmin):
    inlines = [DetalleVentaInline]
    list_display = ['id', 'fecha', 'fecha_registro', 'cliente', 'vendedor', 'total', 'comision_total', 'metodo_pago', 'es_credito']
    list_filter = ['metodo_pago', 'fecha', 'vendedor', 'es_credito']
    date_hierarchy = 'fecha'

class DetalleCotizacionInline(admin.TabularInline):
    model = DetalleCotizacion
    extra = 1

class CotizacionAdmin(admin.ModelAdmin):
    inlines = [DetalleCotizacionInline]
    list_display = ['numero', 'fecha', 'cliente', 'vendedor', 'total', 'valido_hasta']
    list_filter = ['fecha', 'vendedor']

class ProductoAdmin(admin.ModelAdmin):
    list_display = ['id', 'descripcion', 'categoria', 'costo', 'margen_ganancia', 'precio_venta', 'stock_actual', 'stock_minimo', 'imagen']
    list_editable = ['margen_ganancia', 'precio_venta']
    list_filter = ['categoria']
    search_fields = ['descripcion', 'codigo_barras']

class ClienteAdmin(admin.ModelAdmin):
    list_display = ['id', 'nombre', 'contacto', 'saldo_credito', 'limite_credito', 'fecha_registro']
    search_fields = ['nombre', 'contacto']

class VendedorAdmin(admin.ModelAdmin):
    list_display = ['id', 'nombre', 'contacto', 'comision_porcentaje', 'activo', 'user', 'fecha_registro']
    list_filter = ['activo']

class AbonoAdmin(admin.ModelAdmin):
    list_display = ['id', 'cliente', 'fecha', 'monto', 'venta', 'observacion']
    list_filter = ['fecha', 'cliente']
    date_hierarchy = 'fecha'

class TasasCambioAdmin(admin.ModelAdmin):
    list_display = ['moneda', 'tasa', 'actualizado']
    list_editable = ['tasa']

admin.site.register(Producto, ProductoAdmin)
admin.site.register(Cliente, ClienteAdmin)
admin.site.register(Vendedor, VendedorAdmin)
admin.site.register(Venta, VentaAdmin)
admin.site.register(Cotizacion, CotizacionAdmin)
admin.site.register(Abono, AbonoAdmin)
admin.site.register(TasasCambio, TasasCambioAdmin)