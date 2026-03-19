from django.contrib import admin
from .models import Producto, Cliente, Venta, DetalleVenta, Cotizacion, DetalleCotizacion, Vendedor

class DetalleVentaInline(admin.TabularInline):
    model = DetalleVenta
    extra = 1

class VentaAdmin(admin.ModelAdmin):
    inlines = [DetalleVentaInline]
    list_display = ['id', 'fecha', 'fecha_registro', 'cliente', 'vendedor', 'total', 'comision_total', 'metodo_pago']
    list_filter = ['metodo_pago', 'fecha', 'vendedor']
    date_hierarchy = 'fecha'  # Navegación por fecha

class DetalleCotizacionInline(admin.TabularInline):
    model = DetalleCotizacion
    extra = 1

class CotizacionAdmin(admin.ModelAdmin):
    inlines = [DetalleCotizacionInline]
    list_display = ['numero', 'fecha', 'cliente', 'vendedor', 'total', 'valido_hasta']
    list_filter = ['fecha', 'vendedor']

class ProductoAdmin(admin.ModelAdmin):
    list_display = ['id', 'descripcion', 'costo', 'margen_ganancia', 'precio_venta', 'stock_actual', 'imagen']
    list_editable = ['margen_ganancia', 'precio_venta']

admin.site.register(Producto, ProductoAdmin)
admin.site.register(Cliente)
admin.site.register(Vendedor)
admin.site.register(Venta, VentaAdmin)
admin.site.register(Cotizacion, CotizacionAdmin)