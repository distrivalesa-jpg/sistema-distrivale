from django.urls import path
from . import views
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views

urlpatterns = [
    # URLs públicas (sin login)
    path('catalogo-publico/', views.catalogo_publico, name='catalogo_publico'),
    path('catalogo-publico/categoria/<str:categoria>/', views.catalogo_publico_por_categoria, name='catalogo_publico_categoria'),
    path('catalogo-publico/buscar/', views.catalogo_publico_buscar, name='catalogo_publico_buscar'),
    
    # URLs de autenticación
    path('login/', auth_views.LoginView.as_view(template_name='core/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),
    path('cambiar-password/', auth_views.PasswordChangeView.as_view(template_name='core/cambiar_password.html', success_url='/'), name='cambiar_password'),
    
    # URLs privadas (con login)
    path('', views.inicio, name='inicio'),
    path('productos/', views.lista_productos, name='lista_productos'),
    path('productos/agregar/', views.agregar_producto, name='agregar_producto'),
    path('productos/editar/<int:producto_id>/', views.editar_producto, name='editar_producto'),
    path('clientes/', views.lista_clientes, name='lista_clientes'),
    path('clientes/agregar/', views.agregar_cliente, name='agregar_cliente'),
    path('clientes/editar/<int:cliente_id>/', views.editar_cliente, name='editar_cliente'),
    path('clientes/<int:cliente_id>/estado_cuenta/', views.estado_cuenta, name='estado_cuenta'),
    path('clientes/<int:cliente_id>/abonos/', views.lista_abonos, name='lista_abonos'),
    path('clientes/<int:cliente_id>/abonos/nuevo/', views.nuevo_abono, name='nuevo_abono'),
    path('abonos/editar/<int:abono_id>/', views.editar_abono, name='editar_abono'),
    path('clientes/<int:cliente_id>/estado_cuenta/pdf/', views.estado_cuenta_pdf, name='estado_cuenta_pdf'),
    path('vendedores/', views.lista_vendedores, name='lista_vendedores'),
    path('vendedores/agregar/', views.agregar_vendedor, name='agregar_vendedor'),
    path('vendedores/editar/<int:vendedor_id>/', views.editar_vendedor, name='editar_vendedor'),
    path('ventas/nueva/', views.nueva_venta, name='nueva_venta'),
    path('ventas/', views.lista_ventas, name='lista_ventas'),
    path('ventas/<int:venta_id>/', views.detalle_venta, name='detalle_venta'),
    path('ventas/<int:venta_id>/editar/', views.editar_venta, name='editar_venta'),
    path('ventas/<int:venta_id>/nota/', views.nota_entrega_pdf, name='nota_entrega_pdf'),
    path('reportes/', views.reporte_mensual, name='reporte_mensual'),
    path('reportes/exportar/', views.exportar_reporte_excel, name='exportar_reporte'),
    path('reportes/pdf/', views.exportar_reporte_pdf, name='exportar_reporte_pdf'),
    path('cotizaciones/', views.lista_cotizaciones, name='lista_cotizaciones'),
    path('cotizaciones/nueva/', views.nueva_cotizacion, name='nueva_cotizacion'),
    path('cotizaciones/<int:cotizacion_id>/', views.detalle_cotizacion, name='detalle_cotizacion'),
    path('cotizaciones/<int:cotizacion_id>/pdf/', views.generar_pdf_cotizacion, name='generar_pdf_cotizacion'),
    path('cotizaciones/<int:cotizacion_id>/convertir/', views.convertir_cotizacion_a_venta, name='convertir_cotizacion_a_venta'),
    path('cotizaciones/<int:cotizacion_id>/editar/', views.editar_cotizacion, name='editar_cotizacion'),
    path('catalogo/', views.catalogo_productos, name='catalogo_productos'),
    path('catalogo/pdf/', views.catalogo_pdf, name='catalogo_pdf'),
    path('catalogo/categoria/<str:categoria>/', views.catalogo_por_categoria, name='catalogo_por_categoria'),
    
    # NUEVAS URLs para Lista de Precios
    path('lista-precios/', views.lista_precios, name='lista_precios'),
    path('lista-precios/pdf/', views.lista_precios_pdf, name='lista_precios_pdf'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)