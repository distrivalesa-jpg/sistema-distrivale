# -*- coding: utf-8 -*-
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from django.db.models import Sum, F
from .models import Producto, Cliente, Venta, DetalleVenta, Cotizacion, DetalleCotizacion, Vendedor, Abono, TasasCambio
from datetime import datetime, timedelta
from django.http import HttpResponse
import openpyxl
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
import os
from django.conf import settings
from decimal import Decimal
from django.contrib.auth.decorators import login_required
from .decorators import vendedor_required, admin_required
from django.db.models import Q

# ============================================
# FUNCIÓN DE INICIO (DASHBOARD)
# ============================================
@login_required
def inicio(request):
    hoy = timezone.now().date()
    primer_dia_mes = datetime(hoy.year, hoy.month, 1)
    
    if hasattr(request.user, 'vendedor'):
        ventas_hoy = Venta.objects.filter(vendedor=request.user.vendedor, fecha__date=hoy)
        ventas_mes = Venta.objects.filter(vendedor=request.user.vendedor, fecha__date__gte=primer_dia_mes)
        ultimas_ventas = Venta.objects.filter(vendedor=request.user.vendedor).order_by('-fecha')[:10]
    else:
        ventas_hoy = Venta.objects.filter(fecha__date=hoy)
        ventas_mes = Venta.objects.filter(fecha__date__gte=primer_dia_mes)
        ultimas_ventas = Venta.objects.all().order_by('-fecha')[:10]
    
    total_hoy = ventas_hoy.aggregate(total=Sum('total'))['total'] or 0
    cantidad_ventas_hoy = ventas_hoy.count()
    total_mes = ventas_mes.aggregate(total=Sum('total'))['total'] or 0
    cantidad_ventas_mes = ventas_mes.count()
    
    productos_bajos = Producto.objects.filter(stock_actual__lte=F('stock_minimo')).order_by('stock_actual')[:10]
    cantidad_stock_bajo = productos_bajos.count()
    clientes_saldo = Cliente.objects.filter(saldo_credito__gt=0).order_by('-saldo_credito')[:10]
    
    top_productos = DetalleVenta.objects.filter(venta__fecha__date__gte=primer_dia_mes).values('producto__descripcion').annotate(total_vendido=Sum('cantidad')).order_by('-total_vendido')[:10]
    
    top_vendedores = Venta.objects.filter(fecha__date__gte=primer_dia_mes, vendedor__isnull=False).values('vendedor__nombre').annotate(total_ventas=Sum('total'), total_comisiones=Sum('comision_total')).order_by('-total_ventas')[:10]
    
    alertas = []
    if cantidad_stock_bajo > 0:
        alertas.append({'tipo': 'warning', 'mensaje': f'{cantidad_stock_bajo} productos tienen stock bajo. Revisa inventario.', 'link': 'lista_productos'})
    if clientes_saldo.count() > 0:
        alertas.append({'tipo': 'info', 'mensaje': f'{clientes_saldo.count()} clientes tienen saldo pendiente por cobrar.', 'link': 'lista_clientes'})
    cotizaciones_por_vencer = Cotizacion.objects.filter(valido_hasta__gte=hoy, valido_hasta__lte=hoy + timedelta(days=3)).count()
    if cotizaciones_por_vencer > 0:
        alertas.append({'tipo': 'info', 'mensaje': f'{cotizaciones_por_vencer} cotizaciones estan proximas a vencer.', 'link': 'lista_cotizaciones'})
    
    context = {
        'hoy': hoy, 
        'total_hoy': total_hoy, 
        'cantidad_ventas_hoy': cantidad_ventas_hoy, 
        'total_mes': total_mes, 
        'cantidad_ventas_mes': cantidad_ventas_mes, 
        'productos_bajos': productos_bajos, 
        'cantidad_stock_bajo': cantidad_stock_bajo, 
        'clientes_saldo': clientes_saldo, 
        'top_productos': top_productos, 
        'top_vendedores': top_vendedores, 
        'ultimas_ventas': ultimas_ventas, 
        'alertas': alertas,
        'es_vendedor': hasattr(request.user, 'vendedor')
    }
    return render(request, 'core/inicio.html', context)


# ============================================
# VENDEDORES
# ============================================
@login_required
@admin_required
def lista_vendedores(request):
    vendedores = Vendedor.objects.all().order_by('nombre')
    return render(request, 'core/lista_vendedores.html', {'vendedores': vendedores})

@login_required
@admin_required
def agregar_vendedor(request):
    if request.method == 'POST':
        v = Vendedor()
        v.nombre = request.POST.get('nombre')
        v.contacto = request.POST.get('contacto')
        v.comision_porcentaje = float(request.POST.get('comision_porcentaje', 0))
        v.activo = request.POST.get('activo') == 'on'
        v.save()
        messages.success(request, 'Vendedor agregado correctamente')
        return redirect('lista_vendedores')
    return render(request, 'core/agregar_vendedor.html')

@login_required
@admin_required
def editar_vendedor(request, vendedor_id):
    v = get_object_or_404(Vendedor, id=vendedor_id)
    if request.method == 'POST':
        v.nombre = request.POST.get('nombre')
        v.contacto = request.POST.get('contacto')
        v.comision_porcentaje = float(request.POST.get('comision_porcentaje', 0))
        v.activo = request.POST.get('activo') == 'on'
        v.save()
        messages.success(request, 'Vendedor actualizado correctamente')
        return redirect('lista_vendedores')
    return render(request, 'core/editar_vendedor.html', {'vendedor': v})


# ============================================
# PRODUCTOS
# ============================================
@login_required
def lista_productos(request):
    productos = Producto.objects.all().order_by('descripcion')
    bajos = productos.filter(stock_actual__lte=F('stock_minimo'))
    return render(request, 'core/lista_productos.html', {'productos': productos, 'productos_bajos': bajos})

@login_required
def agregar_producto(request):
    if request.method == 'POST':
        p = Producto()
        p.codigo_barras = request.POST.get('codigo_barras')
        p.descripcion = request.POST.get('descripcion')
        p.categoria = request.POST.get('categoria')
        p.stock_actual = int(request.POST.get('stock_actual', 0))
        p.stock_minimo = int(request.POST.get('stock_minimo', 5))
        p.costo = float(request.POST.get('costo', 0))
        p.margen_ganancia = float(request.POST.get('margen_ganancia', 30))
        p.precio_venta = p.calcular_precio_venta()
        pm = request.POST.get('precio_venta')
        if pm and float(pm) > 0:
            p.precio_venta = float(pm)
        if 'imagen' in request.FILES:
            p.imagen = request.FILES['imagen']
        p.save()
        messages.success(request, 'Producto agregado correctamente')
        return redirect('lista_productos')
    return render(request, 'core/agregar_producto.html')

@login_required
def editar_producto(request, producto_id):
    p = get_object_or_404(Producto, id=producto_id)
    if request.method == 'POST':
        p.codigo_barras = request.POST.get('codigo_barras')
        p.descripcion = request.POST.get('descripcion')
        p.categoria = request.POST.get('categoria')
        p.stock_actual = int(request.POST.get('stock_actual', 0))
        p.stock_minimo = int(request.POST.get('stock_minimo', 5))
        p.costo = float(request.POST.get('costo', 0))
        p.margen_ganancia = float(request.POST.get('margen_ganancia', 30))
        pa = p.calcular_precio_venta()
        pm = request.POST.get('precio_venta')
        if pm and float(pm) > 0:
            p.precio_venta = float(pm)
        else:
            p.precio_venta = pa
        if 'imagen' in request.FILES:
            p.imagen = request.FILES['imagen']
        if request.POST.get('eliminar_imagen') == 'on':
            if p.imagen:
                p.imagen.delete()
            p.imagen = None
        p.save()
        messages.success(request, 'Producto actualizado correctamente')
        return redirect('lista_productos')
    return render(request, 'core/editar_producto.html', {'producto': p})


# ============================================
# CLIENTES
# ============================================
@login_required
def lista_clientes(request):
    clientes = Cliente.objects.all().order_by('nombre')
    return render(request, 'core/lista_clientes.html', {'clientes': clientes})

@login_required
def agregar_cliente(request):
    if request.method == 'POST':
        c = Cliente()
        c.nombre = request.POST.get('nombre')
        c.contacto = request.POST.get('contacto')
        c.saldo_credito = float(request.POST.get('saldo_credito', 0))
        c.limite_credito = float(request.POST.get('limite_credito', 0))
        c.save()
        messages.success(request, 'Cliente agregado correctamente')
        return redirect('lista_clientes')
    return render(request, 'core/agregar_cliente.html')

@login_required
def editar_cliente(request, cliente_id):
    c = get_object_or_404(Cliente, id=cliente_id)
    if request.method == 'POST':
        c.nombre = request.POST.get('nombre')
        c.contacto = request.POST.get('contacto')
        c.saldo_credito = float(request.POST.get('saldo_credito', 0))
        c.limite_credito = float(request.POST.get('limite_credito', 0))
        c.save()
        messages.success(request, 'Cliente actualizado correctamente')
        return redirect('lista_clientes')
    return render(request, 'core/editar_cliente.html', {'cliente': c})


# ============================================
# VENTAS
# ============================================
@login_required
def nueva_venta(request):
    productos = Producto.objects.filter(stock_actual__gt=0).order_by('descripcion')
    clientes = Cliente.objects.all().order_by('nombre')
    vendedores = Vendedor.objects.filter(activo=True).order_by('nombre')
    
    if request.method == 'POST':
        fecha_str = request.POST.get('fecha_venta')
        if fecha_str:
            try:
                fecha_venta = datetime.strptime(fecha_str, '%Y-%m-%d').date()
            except:
                fecha_venta = timezone.now().date()
        else:
            fecha_venta = timezone.now().date()
        
        confirmar_futura = request.POST.get('confirmar_futura') == 'on'
        es_credito = request.POST.get('es_credito') == 'on'
        
        with transaction.atomic():
            venta = Venta()
            venta.fecha = datetime.combine(fecha_venta, datetime.now().time())
            venta.fecha_registro = timezone.now()
            venta.es_credito = es_credito
            
            cid = request.POST.get('cliente')
            if cid:
                venta.cliente = Cliente.objects.get(id=cid)
            
            if hasattr(request.user, 'vendedor'):
                venta.vendedor = request.user.vendedor
            else:
                vid = request.POST.get('vendedor')
                if vid:
                    venta.vendedor = Vendedor.objects.get(id=vid)
                
            venta.metodo_pago = request.POST.get('metodo_pago', 'EFECTIVO')
            venta.save()
            
            total = 0.0
            pids = request.POST.getlist('producto_id[]')
            cantidades = request.POST.getlist('cantidad[]')
            
            for i in range(len(pids)):
                if pids[i] and cantidades[i] and int(cantidades[i]) > 0:
                    producto = Producto.objects.get(id=pids[i])
                    cantidad = int(cantidades[i])
                    
                    if producto.stock_actual >= cantidad:
                        d = DetalleVenta()
                        d.venta = venta
                        d.producto = producto
                        d.cantidad = cantidad
                        d.precio_unitario = producto.precio_venta
                        d.save()
                        
                        producto.stock_actual -= cantidad
                        producto.save()
                        
                        precio_float = float(producto.precio_venta)
                        total += cantidad * precio_float
                    else:
                        messages.error(request, f'Stock insuficiente para {producto.descripcion}')
                        transaction.set_rollback(True)
                        return redirect('nueva_venta')
            
            venta.total = total
            venta.save()
            
            if es_credito and venta.cliente:
                venta.cliente.saldo_credito += Decimal(str(total))
                venta.cliente.save()
            
            if fecha_venta > timezone.now().date():
                messages.warning(request, f'Venta #{venta.id} registrada con FECHA FUTURA: {fecha_venta.strftime("%d/%m/%Y")}')
            else:
                messages.success(request, f'Venta #{venta.id} registrada. Total: ${total:.2f}')
            
            return redirect('lista_ventas')
    
    fecha_hoy = timezone.now().date().strftime('%Y-%m-%d')
    
    context = {
        'productos': productos,
        'clientes': clientes,
        'vendedores': vendedores,
        'fecha_hoy': fecha_hoy,
        'es_vendedor': hasattr(request.user, 'vendedor')
    }
    return render(request, 'core/nueva_venta.html', context)

@login_required
def lista_ventas(request):
    if hasattr(request.user, 'vendedor'):
        ventas = Venta.objects.filter(vendedor=request.user.vendedor).order_by('-fecha')[:100]
    else:
        ventas = Venta.objects.all().order_by('-fecha')[:100]
    hoy = timezone.now().date()
    return render(request, 'core/lista_ventas.html', {'ventas': ventas, 'hoy': hoy})

@login_required
def detalle_venta(request, venta_id):
    venta = get_object_or_404(Venta, id=venta_id)
    if hasattr(request.user, 'vendedor') and venta.vendedor != request.user.vendedor:
        messages.error(request, 'No tienes permiso para ver esta venta')
        return redirect('lista_ventas')
    detalles = venta.detalles.all()
    return render(request, 'core/detalle_venta.html', {'venta': venta, 'detalles': detalles})

@login_required
def editar_venta(request, venta_id):
    venta = get_object_or_404(Venta, id=venta_id)
    if hasattr(request.user, 'vendedor') and venta.vendedor != request.user.vendedor:
        messages.error(request, 'No tienes permiso para editar esta venta')
        return redirect('lista_ventas')
        
    productos = Producto.objects.filter(stock_actual__gt=0).order_by('descripcion')
    clientes = Cliente.objects.all().order_by('nombre')
    vendedores = Vendedor.objects.filter(activo=True).order_by('nombre')
    detalles = venta.detalles.all()
    
    if request.method == 'POST':
        fecha_str = request.POST.get('fecha_venta')
        if fecha_str:
            try:
                fecha_venta = datetime.strptime(fecha_str, '%Y-%m-%d').date()
                venta.fecha = datetime.combine(fecha_venta, venta.fecha.time())
            except:
                pass
        
        cid = request.POST.get('cliente')
        if cid:
            venta.cliente = Cliente.objects.get(id=cid)
        else:
            venta.cliente = None
            
        if not hasattr(request.user, 'vendedor'):
            vid = request.POST.get('vendedor')
            if vid:
                venta.vendedor = Vendedor.objects.get(id=vid)
            else:
                venta.vendedor = None
            
        venta.metodo_pago = request.POST.get('metodo_pago', 'EFECTIVO')
        venta.es_credito = request.POST.get('es_credito') == 'on'
        
        venta.detalles.all().delete()
        
        total = 0.0
        pids = request.POST.getlist('producto_id[]')
        cantidades = request.POST.getlist('cantidad[]')
        
        for i in range(len(pids)):
            if pids[i] and int(cantidades[i]) > 0:
                producto = Producto.objects.get(id=pids[i])
                cantidad = int(cantidades[i])
                
                d = DetalleVenta()
                d.venta = venta
                d.producto = producto
                d.cantidad = cantidad
                d.precio_unitario = producto.precio_venta
                d.save()
                
                precio_float = float(producto.precio_venta)
                total += cantidad * precio_float
        
        venta.total = total
        venta.save()
        
        messages.success(request, f'Venta #{venta.id} actualizada correctamente')
        return redirect('lista_ventas')
    
    fecha_actual = venta.fecha.strftime('%Y-%m-%d')
    
    context = {
        'venta': venta,
        'detalles': detalles,
        'productos': productos,
        'clientes': clientes,
        'vendedores': vendedores,
        'fecha_actual': fecha_actual,
        'es_vendedor': hasattr(request.user, 'vendedor')
    }
    return render(request, 'core/editar_venta.html', context)

@login_required
def nota_entrega_pdf(request, venta_id):
    venta = get_object_or_404(Venta, id=venta_id)
    if hasattr(request.user, 'vendedor') and venta.vendedor != request.user.vendedor:
        messages.error(request, 'No tienes permiso para ver esta venta')
        return redirect('lista_ventas')
        
    detalles = venta.detalles.all()
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="nota_{venta.id}.pdf"'
    doc = SimpleDocTemplate(response, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
    elements = []
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='CenteredTitle', parent=styles['Heading1'], alignment=TA_CENTER, spaceAfter=20, textColor=colors.HexColor('#F15A24'), fontSize=18))
    styles.add(ParagraphStyle(name='LeftAlign', parent=styles['Normal'], alignment=TA_LEFT, fontSize=9))
    styles.add(ParagraphStyle(name='CompanyName', parent=styles['Normal'], alignment=TA_CENTER, fontSize=12, textColor=colors.HexColor('#F15A24'), spaceAfter=5))
    styles.add(ParagraphStyle(name='Slogan', parent=styles['Normal'], alignment=TA_CENTER, fontSize=10, textColor=colors.HexColor('#4A4A4A'), spaceAfter=10))
    hp = os.path.join(settings.BASE_DIR, 'core/static/core/images/header.jpg')
    if os.path.exists(hp):
        try:
            header = Image(hp, width=7.5*inch, height=1.5*inch)
            elements.append(header)
            elements.append(Spacer(1, 0.2*inch))
        except:
            pass
    lp = os.path.join(settings.BASE_DIR, 'core/static/core/images/logo.jpg')
    if os.path.exists(lp):
        try:
            logo = Image(lp, width=1.5*inch, height=0.75*inch)
            logo.hAlign = TA_CENTER
            elements.append(logo)
        except:
            pass
    elements.append(Paragraph("DISTRIVALE S.A.", styles['CompanyName']))
    elements.append(Paragraph("Tu proyecto en puerta. Sin recargo.", styles['Slogan']))
    elements.append(Spacer(1, 0.2*inch))
    elements.append(Paragraph(f"NOTA DE ENTREGA N° {venta.id}", styles['CenteredTitle']))
    vn = venta.vendedor.nombre if venta.vendedor else "No asignado"
    fd = [[f"Fecha: {venta.fecha.strftime('%d/%m/%Y %H:%M')}", f"Vendedor: {vn}"], [f"Pago: {venta.get_metodo_pago_display()}", ""]]
    ft = Table(fd, colWidths=[3.5*inch, 3.5*inch])
    ft.setStyle(TableStyle([('FONTNAME', (0,0), (-1,-1), 'Helvetica'), ('FONTSIZE', (0,0), (-1,-1), 10), ('ALIGN', (0,0), (-1,-1), 'CENTER')]))
    elements.append(ft)
    elements.append(Spacer(1, 0.2*inch))
    cn = venta.cliente.nombre if venta.cliente else "PUBLICO GENERAL"
    cc = venta.cliente.contacto if venta.cliente and venta.cliente.contacto else "-"
    cd = [["CLIENTE:", cn], ["CONTACTO:", cc]]
    ct = Table(cd, colWidths=[1.5*inch, 5.5*inch])
    ct.setStyle(TableStyle([('FONTNAME', (0,0), (-1,-1), 'Helvetica-Bold'), ('FONTSIZE', (0,0), (-1,-1), 10), ('TEXTCOLOR', (0,0), (-1,-1), colors.HexColor('#4A4A4A'))]))
    elements.append(ct)
    elements.append(Spacer(1, 0.3*inch))
    data = [['Cant.', 'Producto', 'P.Unitario', 'Subtotal']]
    for d in detalles:
        desc = Paragraph(d.producto.descripcion, styles['LeftAlign'])
        data.append([str(d.cantidad), desc, f"${d.precio_unitario}", f"${d.subtotal()}"])
    data.append(['', '', 'TOTAL:', f"${venta.total}"])
    tabla = Table(data, colWidths=[0.7*inch, 3.8*inch, 1*inch, 1*inch])
    tabla.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#F15A24')), ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke), ('ALIGN', (0,0), (-1,0), 'CENTER'), ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'), ('FONTSIZE', (0,0), (-1,0), 11), ('BOTTOMPADDING', (0,0), (-1,0), 10), ('ALIGN', (0,1), (0,-2), 'CENTER'), ('ALIGN', (2,1), (2,-2), 'CENTER'), ('ALIGN', (3,1), (3,-2), 'CENTER'), ('VALIGN', (0,1), (-1,-2), 'TOP'), ('FONTSIZE', (0,1), (-1,-2), 9), ('GRID', (0,0), (-1,-2), 1, colors.lightgrey), ('BACKGROUND', (-2,-1), (-1,-1), colors.HexColor('#F15A24')), ('TEXTCOLOR', (-2,-1), (-1,-1), colors.whitesmoke), ('FONTNAME', (-2,-1), (-1,-1), 'Helvetica-Bold'), ('ALIGN', (-2,-1), (-1,-1), 'CENTER'), ('FONTSIZE', (-2,-1), (-1,-1), 11)]))
    elements.append(tabla)
    elements.append(Spacer(1, 0.3*inch))
    fd2 = [["_________________________", "_________________________"], ["Firma del Cliente", "Firma del Vendedor"], ["", ""], ["OBSERVACIONES:", ""], ["_____________________________________________", ""], ["_____________________________________________", ""]]
    ft2 = Table(fd2, colWidths=[3.5*inch, 3.5*inch])
    ft2.setStyle(TableStyle([('FONTNAME', (0,0), (-1,-1), 'Helvetica'), ('FONTSIZE', (0,0), (-1,-1), 9), ('ALIGN', (0,0), (-1,-1), 'CENTER'), ('SPAN', (0,3), (1,3)), ('SPAN', (0,4), (1,4)), ('SPAN', (0,5), (1,5))]))
    elements.append(ft2)
    doc.build(elements)
    return response


# ============================================
# REPORTES
# ============================================
@login_required
def reporte_mensual(request):
    mes = request.GET.get('mes', timezone.now().month)
    anio = request.GET.get('anio', timezone.now().year)
    tipo = request.GET.get('tipo', 'general')
    vendedor_id = request.GET.get('vendedor')
    
    try:
        mes = int(mes)
        anio = int(anio)
    except:
        mes = timezone.now().month
        anio = timezone.now().year
    
    fecha_inicio = datetime(anio, mes, 1)
    if mes == 12:
        fecha_fin = datetime(anio + 1, 1, 1) - timedelta(days=1)
    else:
        fecha_fin = datetime(anio, mes + 1, 1) - timedelta(days=1)
    
    ventas_query = Venta.objects.filter(fecha__date__gte=fecha_inicio, fecha__date__lte=fecha_fin)
    
    if hasattr(request.user, 'vendedor'):
        ventas_query = ventas_query.filter(vendedor=request.user.vendedor)
        tipo = 'vendedor'
        vendedor_id = request.user.vendedor.id
        vendedor_sel = request.user.vendedor
        titulo = f"Mis Ventas - {mes}/{anio}"
    elif tipo == 'vendedor' and vendedor_id:
        ventas_query = ventas_query.filter(vendedor_id=vendedor_id)
        vendedor_sel = get_object_or_404(Vendedor, id=vendedor_id)
        titulo = f"Reporte de {vendedor_sel.nombre} - {mes}/{anio}"
    else:
        tipo = 'general'
        vendedor_sel = None
        titulo = f"Reporte General - {mes}/{anio}"
    
    ventas = ventas_query.order_by('-fecha')
    
    total_ingresos = ventas.aggregate(total=Sum('total'))['total'] or 0
    total_comisiones = ventas.aggregate(total=Sum('comision_total'))['total'] or 0
    
    detalles = DetalleVenta.objects.filter(venta__in=ventas)
    costo_total = 0
    for d in detalles:
        costo_total += d.cantidad * d.producto.costo
    utilidad = total_ingresos - costo_total
    
    ventas_efectivo = ventas.filter(metodo_pago='EFECTIVO').aggregate(total=Sum('total'))['total'] or 0
    ventas_credito = ventas.filter(metodo_pago='CREDITO').aggregate(total=Sum('total'))['total'] or 0
    ventas_tarjeta = ventas.filter(metodo_pago='TARJETA').aggregate(total=Sum('total'))['total'] or 0
    
    vendedores = Vendedor.objects.filter(activo=True).order_by('nombre')
    
    context = {
        'titulo': titulo,
        'mes': mes,
        'anio': anio,
        'tipo': tipo,
        'vendedor_sel': vendedor_sel,
        'vendedores': vendedores,
        'fecha_inicio': fecha_inicio.strftime('%d/%m/%Y'),
        'fecha_fin': fecha_fin.strftime('%d/%m/%Y'),
        'ventas': ventas,
        'total_ingresos': total_ingresos,
        'total_comisiones': total_comisiones,
        'costo_total': costo_total,
        'utilidad': utilidad,
        'ventas_efectivo': ventas_efectivo,
        'ventas_credito': ventas_credito,
        'ventas_tarjeta': ventas_tarjeta,
        'cantidad_ventas': ventas.count(),
        'meses': range(1, 13),
        'anios': range(2020, 2031),
        'es_vendedor': hasattr(request.user, 'vendedor')
    }
    return render(request, 'core/reporte_mensual.html', context)

@login_required
def exportar_reporte_pdf(request):
    mes = int(request.GET.get('mes', timezone.now().month))
    anio = int(request.GET.get('anio', timezone.now().year))
    tipo = request.GET.get('tipo', 'general')
    vendedor_id = request.GET.get('vendedor')
    
    fecha_inicio = datetime(anio, mes, 1)
    if mes == 12:
        fecha_fin = datetime(anio + 1, 1, 1) - timedelta(days=1)
    else:
        fecha_fin = datetime(anio, mes + 1, 1) - timedelta(days=1)
    
    ventas_query = Venta.objects.filter(fecha__date__gte=fecha_inicio, fecha__date__lte=fecha_fin)
    
    if hasattr(request.user, 'vendedor'):
        ventas_query = ventas_query.filter(vendedor=request.user.vendedor)
        titulo = f"Mis Ventas - {mes}/{anio}"
    elif tipo == 'vendedor' and vendedor_id:
        ventas_query = ventas_query.filter(vendedor_id=vendedor_id)
        vendedor = Vendedor.objects.get(id=vendedor_id)
        titulo = f"Reporte de {vendedor.nombre} - {mes}/{anio}"
    else:
        titulo = f"Reporte General - {mes}/{anio}"
    
    ventas = ventas_query.order_by('-fecha')
    
    total_ingresos = ventas.aggregate(total=Sum('total'))['total'] or 0
    total_comisiones = ventas.aggregate(total=Sum('comision_total'))['total'] or 0
    detalles = DetalleVenta.objects.filter(venta__in=ventas)
    costo_total = 0
    for d in detalles:
        costo_total += d.cantidad * d.producto.costo
    utilidad = total_ingresos - costo_total
    
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="reporte_{mes}_{anio}.pdf"'
    
    doc = SimpleDocTemplate(response, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
    elements = []
    styles = getSampleStyleSheet()
    
    styles.add(ParagraphStyle(name='CenteredTitle', parent=styles['Heading1'], alignment=TA_CENTER, spaceAfter=20, textColor=colors.HexColor('#F15A24'), fontSize=18))
    styles.add(ParagraphStyle(name='LeftAlign', parent=styles['Normal'], alignment=TA_LEFT, fontSize=9))
    styles.add(ParagraphStyle(name='CompanyName', parent=styles['Normal'], alignment=TA_CENTER, fontSize=12, textColor=colors.HexColor('#F15A24'), spaceAfter=5))
    styles.add(ParagraphStyle(name='Slogan', parent=styles['Normal'], alignment=TA_CENTER, fontSize=10, textColor=colors.HexColor('#4A4A4A'), spaceAfter=10))
    
    hp = os.path.join(settings.BASE_DIR, 'core/static/core/images/header.jpg')
    if os.path.exists(hp):
        try:
            header = Image(hp, width=7.5*inch, height=1.5*inch)
            elements.append(header)
            elements.append(Spacer(1, 0.2*inch))
        except:
            pass
    
    lp = os.path.join(settings.BASE_DIR, 'core/static/core/images/logo.jpg')
    if os.path.exists(lp):
        try:
            logo = Image(lp, width=1.5*inch, height=0.75*inch)
            logo.hAlign = TA_CENTER
            elements.append(logo)
        except:
            pass
    
    elements.append(Paragraph("DISTRIVALE S.A.", styles['CompanyName']))
    elements.append(Paragraph("Tu proyecto en puerta. Sin recargo.", styles['Slogan']))
    elements.append(Spacer(1, 0.2*inch))
    
    elements.append(Paragraph(titulo, styles['CenteredTitle']))
    elements.append(Paragraph(f"Período: {fecha_inicio.strftime('%d/%m/%Y')} al {fecha_fin.strftime('%d/%m/%Y')}", styles['Normal']))
    elements.append(Spacer(1, 0.2*inch))
    
    data = [['Fecha', 'Venta #', 'Cliente', 'Total', 'Vendedor']]
    
    for v in ventas:
        data.append([
            v.fecha.strftime('%d/%m/%Y'),
            str(v.id),
            v.cliente.nombre[:20] if v.cliente else 'Público',
            f"${v.total}",
            v.vendedor.nombre[:15] if v.vendedor else '-'
        ])
    
    data.append(['', '', 'TOTALES:', f"${total_ingresos}", ''])
    data.append(['', '', 'COMISIONES:', f"${total_comisiones}", ''])
    data.append(['', '', 'UTILIDAD:', f"${utilidad}", ''])
    
    tabla = Table(data, colWidths=[0.8*inch, 0.6*inch, 2.5*inch, 0.8*inch, 1.5*inch])
    tabla.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#F15A24')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,0), 10),
        ('BOTTOMPADDING', (0,0), (-1,0), 8),
        ('GRID', (0,0), (-1,-4), 1, colors.lightgrey),
        ('BACKGROUND', (-3,-3), (-1,-1), colors.HexColor('#F15A24')),
        ('TEXTCOLOR', (-3,-3), (-1,-1), colors.whitesmoke),
        ('FONTNAME', (-3,-3), (-1,-1), 'Helvetica-Bold'),
    ]))
    
    elements.append(tabla)
    doc.build(elements)
    return response

@login_required
def exportar_reporte_excel(request):
    mes = int(request.GET.get('mes', timezone.now().month))
    anio = int(request.GET.get('anio', timezone.now().year))
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Reporte {mes}-{anio}"
    ws.append(['Producto', 'Cantidad Vendida', 'Ingreso', 'Costo', 'Utilidad'])
    fi = datetime(anio, mes, 1)
    if mes == 12:
        ff = datetime(anio + 1, 1, 1) - timedelta(days=1)
    else:
        ff = datetime(anio, mes + 1, 1) - timedelta(days=1)
    ventas = Venta.objects.filter(fecha__date__gte=fi, fecha__date__lte=ff)
    detalles = DetalleVenta.objects.filter(venta__in=ventas).select_related('producto')
    for d in detalles:
        ingreso = d.cantidad * d.precio_unitario
        costo = d.cantidad * d.producto.costo
        utilidad = ingreso - costo
        ws.append([d.producto.descripcion, d.cantidad, ingreso, costo, utilidad])
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename=reporte_{anio}_{mes}.xlsx'
    wb.save(response)
    return response


# ============================================
# COTIZACIONES
# ============================================
@login_required
def lista_cotizaciones(request):
    if hasattr(request.user, 'vendedor'):
        cotizaciones = Cotizacion.objects.filter(vendedor=request.user.vendedor).order_by('-fecha')
    else:
        cotizaciones = Cotizacion.objects.all().order_by('-fecha')
    hoy = timezone.now().date()
    return render(request, 'core/lista_cotizaciones.html', {'cotizaciones': cotizaciones, 'today': hoy})

@login_required
def nueva_cotizacion(request):
    productos = Producto.objects.all().order_by('descripcion')
    clientes = Cliente.objects.all().order_by('nombre')
    vendedores = Vendedor.objects.filter(activo=True).order_by('nombre')
    
    if request.method == 'POST':
        ultima = Cotizacion.objects.all().order_by('-id').first()
        if ultima:
            n = int(ultima.numero.split('-')[-1]) + 1
            num = f"COT-{str(n).zfill(3)}"
        else:
            num = "COT-001"
        
        cot = Cotizacion()
        cot.numero = num
        
        cid = request.POST.get('cliente')
        if cid:
            cot.cliente = Cliente.objects.get(id=cid)
        
        if hasattr(request.user, 'vendedor'):
            cot.vendedor = request.user.vendedor
        else:
            vid = request.POST.get('vendedor')
            if vid:
                cot.vendedor = Vendedor.objects.get(id=vid)
        
        dv = int(request.POST.get('dias_validez', 15))
        cot.valido_hasta = timezone.now().date() + timedelta(days=dv)
        cot.save()
        
        pids = request.POST.getlist('producto_id[]')
        cantidades = request.POST.getlist('cantidad[]')
        total = 0
        for i in range(len(pids)):
            if pids[i] and int(cantidades[i]) > 0:
                prod = Producto.objects.get(id=pids[i])
                cantidad = int(cantidades[i])
                d = DetalleCotizacion()
                d.cotizacion = cot
                d.producto = prod
                d.cantidad = cantidad
                d.precio_unitario = prod.precio_venta
                d.save()
                total += cantidad * prod.precio_venta
        cot.total = total
        cot.save()
        
        messages.success(request, f'Cotizacion {num} creada')
        return redirect('lista_cotizaciones')
    
    context = {
        'productos': productos,
        'clientes': clientes,
        'vendedores': vendedores,
        'es_vendedor': hasattr(request.user, 'vendedor')
    }
    return render(request, 'core/nueva_cotizacion.html', context)

@login_required
def detalle_cotizacion(request, cotizacion_id):
    cotizacion = get_object_or_404(Cotizacion, id=cotizacion_id)
    if hasattr(request.user, 'vendedor') and cotizacion.vendedor != request.user.vendedor:
        messages.error(request, 'No tienes permiso para ver esta cotización')
        return redirect('lista_cotizaciones')
    detalles = cotizacion.detalles.all()
    return render(request, 'core/detalle_cotizacion.html', {'cotizacion': cotizacion, 'detalles': detalles})

@login_required
def editar_cotizacion(request, cotizacion_id):
    cot = get_object_or_404(Cotizacion, id=cotizacion_id)
    if hasattr(request.user, 'vendedor') and cot.vendedor != request.user.vendedor:
        messages.error(request, 'No tienes permiso para editar esta cotización')
        return redirect('lista_cotizaciones')
        
    productos = Producto.objects.all().order_by('descripcion')
    clientes = Cliente.objects.all().order_by('nombre')
    vendedores = Vendedor.objects.filter(activo=True).order_by('nombre')
    detalles = cot.detalles.all()
    
    if request.method == 'POST':
        cid = request.POST.get('cliente')
        if cid:
            cot.cliente = Cliente.objects.get(id=cid)
        else:
            cot.cliente = None
        
        if not hasattr(request.user, 'vendedor'):
            vid = request.POST.get('vendedor')
            if vid:
                cot.vendedor = Vendedor.objects.get(id=vid)
            else:
                cot.vendedor = None
        
        dv = int(request.POST.get('dias_validez', 15))
        cot.valido_hasta = timezone.now().date() + timedelta(days=dv)
        cot.save()
        
        cot.detalles.all().delete()
        
        pids = request.POST.getlist('producto_id[]')
        cantidades = request.POST.getlist('cantidad[]')
        total = 0
        for i in range(len(pids)):
            if pids[i] and int(cantidades[i]) > 0:
                prod = Producto.objects.get(id=pids[i])
                cantidad = int(cantidades[i])
                d = DetalleCotizacion()
                d.cotizacion = cot
                d.producto = prod
                d.cantidad = cantidad
                d.precio_unitario = prod.precio_venta
                d.save()
                total += cantidad * prod.precio_venta
        cot.total = total
        cot.save()
        
        messages.success(request, 'Cotizacion actualizada')
        return redirect('lista_cotizaciones')
    
    context = {
        'cotizacion': cot,
        'detalles': detalles,
        'productos': productos,
        'clientes': clientes,
        'vendedores': vendedores,
        'es_vendedor': hasattr(request.user, 'vendedor')
    }
    return render(request, 'core/editar_cotizacion.html', context)

@login_required
def generar_pdf_cotizacion(request, cotizacion_id):
    cot = get_object_or_404(Cotizacion, id=cotizacion_id)
    if hasattr(request.user, 'vendedor') and cot.vendedor != request.user.vendedor:
        messages.error(request, 'No tienes permiso para ver esta cotización')
        return redirect('lista_cotizaciones')
        
    detalles = cot.detalles.all()
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="cot_{cot.numero}.pdf"'
    doc = SimpleDocTemplate(response, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
    elements = []
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='CenteredTitle', parent=styles['Heading1'], alignment=TA_CENTER, spaceAfter=20, textColor=colors.HexColor('#F15A24'), fontSize=18))
    styles.add(ParagraphStyle(name='LeftAlign', parent=styles['Normal'], alignment=TA_LEFT, fontSize=9))
    styles.add(ParagraphStyle(name='CompanyName', parent=styles['Normal'], alignment=TA_CENTER, fontSize=12, textColor=colors.HexColor('#F15A24'), spaceAfter=5))
    styles.add(ParagraphStyle(name='Slogan', parent=styles['Normal'], alignment=TA_CENTER, fontSize=10, textColor=colors.HexColor('#4A4A4A'), spaceAfter=10))
    hp = os.path.join(settings.BASE_DIR, 'core/static/core/images/header.jpg')
    if os.path.exists(hp):
        try:
            header = Image(hp, width=7.5*inch, height=1.5*inch)
            elements.append(header)
            elements.append(Spacer(1, 0.2*inch))
        except:
            pass
    lp = os.path.join(settings.BASE_DIR, 'core/static/core/images/logo.jpg')
    if os.path.exists(lp):
        try:
            logo = Image(lp, width=1.5*inch, height=0.75*inch)
            logo.hAlign = TA_CENTER
            elements.append(logo)
        except:
            pass
    elements.append(Paragraph("DISTRIVALE S.A.", styles['CompanyName']))
    elements.append(Paragraph("Tu proyecto en puerta. Sin recargo.", styles['Slogan']))
    elements.append(Spacer(1, 0.2*inch))
    elements.append(Paragraph(f"COTIZACION {cot.numero}", styles['CenteredTitle']))
    vn = cot.vendedor.nombre if cot.vendedor else "No asignado"
    fd = [[f"Fecha: {cot.fecha.strftime('%d/%m/%Y')}", f"Valido: {cot.valido_hasta.strftime('%d/%m/%Y')}"], [f"Vendedor: {vn}", ""]]
    ft = Table(fd, colWidths=[3.5*inch, 3.5*inch])
    ft.setStyle(TableStyle([('FONTNAME', (0,0), (-1,-1), 'Helvetica'), ('FONTSIZE', (0,0), (-1,-1), 10), ('ALIGN', (0,0), (-1,-1), 'CENTER')]))
    elements.append(ft)
    elements.append(Spacer(1, 0.2*inch))
    cn = cot.cliente.nombre if cot.cliente else "PUBLICO GENERAL"
    cc = cot.cliente.contacto if cot.cliente and cot.cliente.contacto else "-"
    cd = [["CLIENTE:", cn], ["CONTACTO:", cc]]
    ct = Table(cd, colWidths=[1.5*inch, 5.5*inch])
    ct.setStyle(TableStyle([('FONTNAME', (0,0), (-1,-1), 'Helvetica-Bold'), ('FONTSIZE', (0,0), (-1,-1), 10), ('TEXTCOLOR', (0,0), (-1,-1), colors.HexColor('#4A4A4A'))]))
    elements.append(ct)
    elements.append(Spacer(1, 0.3*inch))
    data = [['Cant.', 'Producto', 'P.Unitario', 'Subtotal']]
    for d in detalles:
        desc = Paragraph(d.producto.descripcion, styles['LeftAlign'])
        data.append([str(d.cantidad), desc, f"${d.precio_unitario}", f"${d.subtotal()}"])
    data.append(['', '', 'TOTAL:', f"${cot.total}"])
    tabla = Table(data, colWidths=[0.7*inch, 3.8*inch, 1*inch, 1*inch])
    tabla.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor('#F15A24')), ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke), ('ALIGN', (0,0), (-1,0), 'CENTER'), ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'), ('FONTSIZE', (0,0), (-1,0), 11), ('BOTTOMPADDING', (0,0), (-1,0), 10), ('ALIGN', (0,1), (0,-2), 'CENTER'), ('ALIGN', (2,1), (2,-2), 'CENTER'), ('ALIGN', (3,1), (3,-2), 'CENTER'), ('VALIGN', (0,1), (-1,-2), 'TOP'), ('FONTSIZE', (0,1), (-1,-2), 9), ('GRID', (0,0), (-1,-2), 1, colors.lightgrey), ('BACKGROUND', (-2,-1), (-1,-1), colors.HexColor('#F15A24')), ('TEXTCOLOR', (-2,-1), (-1,-1), colors.whitesmoke), ('FONTNAME', (-2,-1), (-1,-1), 'Helvetica-Bold'), ('ALIGN', (-2,-1), (-1,-1), 'CENTER'), ('FONTSIZE', (-2,-1), (-1,-1), 11)]))
    elements.append(tabla)
    elements.append(Spacer(1, 0.3*inch))
    notas = ParagraphStyle('Notas', parent=styles['Normal'], fontSize=8, textColor=colors.gray, alignment=TA_LEFT)
    elements.append(Paragraph("<b>Notas:</b>", styles['Normal']))
    elements.append(Paragraph("• Validez 15 dias.", notas))
    elements.append(Paragraph("• Precios incluyen IVA.", notas))
    elements.append(Paragraph("• Sujeto a disponibilidad.", notas))
    doc.build(elements)
    return response

@login_required
def convertir_cotizacion_a_venta(request, cotizacion_id):
    cot = get_object_or_404(Cotizacion, id=cotizacion_id)
    if hasattr(request.user, 'vendedor') and cot.vendedor != request.user.vendedor:
        messages.error(request, 'No tienes permiso para convertir esta cotización')
        return redirect('lista_cotizaciones')
        
    if request.method == 'POST':
        with transaction.atomic():
            venta = Venta()
            venta.cliente = cot.cliente
            venta.vendedor = cot.vendedor
            venta.metodo_pago = request.POST.get('metodo_pago', 'EFECTIVO')
            venta.save()
            total = 0.0
            pids = request.POST.getlist('producto_id[]')
            cantidades = request.POST.getlist('cantidad[]')
            for i in range(len(pids)):
                if pids[i] and int(cantidades[i]) > 0:
                    prod = Producto.objects.get(id=pids[i])
                    cantidad = int(cantidades[i])
                    if prod.stock_actual >= cantidad:
                        d = DetalleVenta()
                        d.venta = venta
                        d.producto = prod
                        d.cantidad = cantidad
                        d.precio_unitario = prod.precio_venta
                        d.save()
                        prod.stock_actual -= cantidad
                        prod.save()
                        precio_float = float(prod.precio_venta)
                        total += cantidad * precio_float
                    else:
                        messages.error(request, f'Stock insuficiente {prod.descripcion}')
                        transaction.set_rollback(True)
                        return redirect('convertir_cotizacion_a_venta', cotizacion_id=cotizacion_id)
            venta.total = total
            venta.save()
            messages.success(request, f'Venta #{venta.id} desde {cot.numero}')
            return redirect('lista_ventas')
    productos = Producto.objects.all().order_by('descripcion')
    detalles = cot.detalles.all()
    return render(request, 'core/convertir_cotizacion.html', {'cotizacion': cot, 'detalles': detalles, 'productos': productos})


# ============================================
# CATÁLOGO DE PRODUCTOS (PRIVADO)
# ============================================
@login_required
def catalogo_productos(request):
    productos = Producto.objects.all().order_by('categoria', 'descripcion')
    cats = Producto.objects.values_list('categoria', flat=True).distinct().order_by('categoria')
    return render(request, 'core/catalogo_productos.html', {'productos': productos, 'categorias': [c for c in cats if c]})

@login_required
def catalogo_por_categoria(request, categoria):
    productos = Producto.objects.filter(categoria=categoria).order_by('descripcion')
    return render(request, 'core/catalogo_productos.html', {'productos': productos, 'categoria_actual': categoria})

@login_required
def catalogo_pdf(request):
    productos = Producto.objects.all().order_by('categoria', 'descripcion')
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="catalogo_distrivale.pdf"'
    doc = SimpleDocTemplate(response, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
    elements = []
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='CenteredTitle', parent=styles['Heading1'], alignment=TA_CENTER, spaceAfter=20, textColor=colors.HexColor('#F15A24'), fontSize=24))
    styles.add(ParagraphStyle(name='CompanyName', parent=styles['Normal'], alignment=TA_CENTER, fontSize=14, textColor=colors.HexColor('#4A4A4A'), spaceAfter=5))
    styles.add(ParagraphStyle(name='Slogan', parent=styles['Normal'], alignment=TA_CENTER, fontSize=12, textColor=colors.HexColor('#F15A24'), spaceAfter=20))
    styles.add(ParagraphStyle(name='Categoria', parent=styles['Heading2'], fontSize=16, textColor=colors.HexColor('#F15A24'), spaceAfter=10, spaceBefore=20))
    styles.add(ParagraphStyle(name='ProductoNombre', parent=styles['Normal'], fontSize=11, textColor=colors.HexColor('#4A4A4A'), spaceAfter=2))
    hp = os.path.join(settings.BASE_DIR, 'core/static/core/images/header.jpg')
    if os.path.exists(hp):
        try:
            header = Image(hp, width=7.5*inch, height=1.5*inch)
            elements.append(header)
            elements.append(Spacer(1, 0.2*inch))
        except:
            pass
    lp = os.path.join(settings.BASE_DIR, 'core/static/core/images/logo.jpg')
    if os.path.exists(lp):
        try:
            logo = Image(lp, width=1.5*inch, height=0.75*inch)
            logo.hAlign = TA_CENTER
            elements.append(logo)
        except:
            pass
    elements.append(Paragraph("DISTRIVALE S.A.", styles['CompanyName']))
    elements.append(Paragraph("Tu proyecto en puerta. Sin recargo.", styles['Slogan']))
    elements.append(Paragraph("CATALOGO DE PRODUCTOS", styles['CenteredTitle']))
    elements.append(Spacer(1, 0.2*inch))
    cats = productos.values_list('categoria', flat=True).distinct()
    for cat in cats:
        if not cat:
            continue
        elements.append(Paragraph(cat.upper(), styles['Categoria']))
        prods = productos.filter(categoria=cat)
        data = []
        row = []
        for i, p in enumerate(prods):
            info = f"<b>{p.descripcion}</b><br/>Precio: ${p.precio_venta}<br/>"
            if p.imagen:
                try:
                    ipath = os.path.join(settings.MEDIA_ROOT, str(p.imagen))
                    if os.path.exists(ipath):
                        img = Image(ipath, width=1.5*inch, height=1.5*inch)
                        img.hAlign = TA_CENTER
                        row.append(img)
                    else:
                        row.append(Paragraph("(Sin imagen)", styles['Normal']))
                except:
                    row.append(Paragraph("(Sin imagen)", styles['Normal']))
            else:
                row.append(Paragraph("(Sin imagen)", styles['Normal']))
            row.append(Paragraph(info, styles['ProductoNombre']))
            if (i + 1) % 2 == 0:
                data.append(row)
                row = []
        if row:
            data.append(row)
        if data:
            t = Table(data, colWidths=[2.5*inch, 2.5*inch])
            t.setStyle(TableStyle([('VALIGN', (0,0), (-1,-1), 'TOP'), ('ALIGN', (0,0), (-1,-1), 'CENTER'), ('FONTSIZE', (0,0), (-1,-1), 10)]))
            elements.append(t)
            elements.append(Spacer(1, 0.3*inch))
    doc.build(elements)
    return response


# ============================================
# ABONOS Y ESTADO DE CUENTA
# ============================================
@login_required
def lista_abonos(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)
    abonos = Abono.objects.filter(cliente=cliente).order_by('-fecha')
    return render(request, 'core/lista_abonos.html', {'cliente': cliente, 'abonos': abonos})

@login_required
def nuevo_abono(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)
    ventas = Venta.objects.filter(cliente=cliente, es_credito=True).order_by('-fecha')
    
    if request.method == 'POST':
        abono = Abono()
        abono.cliente = cliente
        monto_float = float(request.POST.get('monto', 0))
        abono.monto = monto_float
        abono.observacion = request.POST.get('observacion', '')
        venta_id = request.POST.get('venta')
        if venta_id:
            abono.venta = Venta.objects.get(id=venta_id)
        abono.save()
        
        cliente.saldo_credito -= Decimal(str(monto_float))
        cliente.save()
        
        messages.success(request, f'Abono de ${monto_float:.2f} registrado correctamente')
        return redirect('estado_cuenta', cliente_id=cliente.id)
    
    return render(request, 'core/nuevo_abono.html', {'cliente': cliente, 'ventas': ventas})

@login_required
def editar_abono(request, abono_id):
    abono = get_object_or_404(Abono, id=abono_id)
    cliente = abono.cliente
    
    if request.method == 'POST':
        monto_anterior = float(abono.monto)
        nuevo_monto_float = float(request.POST.get('monto', 0))
        
        abono.monto = nuevo_monto_float
        abono.observacion = request.POST.get('observacion', '')
        abono.save()
        
        diferencia = nuevo_monto_float - monto_anterior
        cliente.saldo_credito -= Decimal(str(diferencia))
        cliente.save()
        
        messages.success(request, 'Abono actualizado correctamente')
        return redirect('estado_cuenta', cliente_id=cliente.id)
    
    return render(request, 'core/editar_abono.html', {'abono': abono})

@login_required
def estado_cuenta(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)
    
    ventas = Venta.objects.filter(cliente=cliente).order_by('fecha')
    abonos = Abono.objects.filter(cliente=cliente).order_by('fecha')
    
    movimientos = []
    
    for v in ventas:
        movimientos.append({
            'fecha': v.fecha,
            'tipo': 'VENTA',
            'descripcion': f'Venta #{v.id} - {"Crédito" if v.es_credito else "Contado"}',
            'debe': float(v.total) if v.es_credito else 0,
            'haber': 0,
            'objeto': v
        })
    
    for a in abonos:
        movimientos.append({
            'fecha': a.fecha,
            'tipo': 'ABONO',
            'descripcion': a.observacion or f'Abono',
            'debe': 0,
            'haber': float(a.monto),
            'objeto': a
        })
    
    movimientos.sort(key=lambda x: x['fecha'])
    
    saldo = 0.0
    for m in movimientos:
        saldo += m['debe'] - m['haber']
        m['saldo'] = saldo
    
    total_ventas = sum(float(v.total) for v in ventas if v.es_credito)
    total_abonos = sum(float(a.monto) for a in abonos)
    saldo_actual = total_ventas - total_abonos
    
    context = {
        'cliente': cliente,
        'movimientos': movimientos,
        'total_ventas': total_ventas,
        'total_abonos': total_abonos,
        'saldo_actual': saldo_actual,
    }
    return render(request, 'core/estado_cuenta.html', context)

@login_required
def estado_cuenta_pdf(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)
    
    ventas = Venta.objects.filter(cliente=cliente, es_credito=True).order_by('fecha')
    abonos = Abono.objects.filter(cliente=cliente).order_by('fecha')
    
    movimientos = []
    for v in ventas:
        movimientos.append({
            'fecha': v.fecha,
            'descripcion': f'Venta #{v.id}',
            'debe': float(v.total),
            'haber': 0
        })
    for a in abonos:
        movimientos.append({
            'fecha': a.fecha,
            'descripcion': a.observacion or 'Abono',
            'debe': 0,
            'haber': float(a.monto)
        })
    
    movimientos.sort(key=lambda x: x['fecha'])
    
    saldo = 0.0
    for m in movimientos:
        saldo += m['debe'] - m['haber']
        m['saldo'] = saldo
    
    total_ventas = sum(m['debe'] for m in movimientos)
    total_abonos = sum(m['haber'] for m in movimientos)
    saldo_actual = total_ventas - total_abonos
    
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="estado_cuenta_{cliente.nombre}.pdf"'
    
    doc = SimpleDocTemplate(response, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
    elements = []
    styles = getSampleStyleSheet()
    
    styles.add(ParagraphStyle(name='CenteredTitle', parent=styles['Heading1'], alignment=TA_CENTER, spaceAfter=20, textColor=colors.HexColor('#F15A24'), fontSize=18))
    styles.add(ParagraphStyle(name='LeftAlign', parent=styles['Normal'], alignment=TA_LEFT, fontSize=9))
    styles.add(ParagraphStyle(name='CompanyName', parent=styles['Normal'], alignment=TA_CENTER, fontSize=12, textColor=colors.HexColor('#F15A24'), spaceAfter=5))
    styles.add(ParagraphStyle(name='Slogan', parent=styles['Normal'], alignment=TA_CENTER, fontSize=10, textColor=colors.HexColor('#4A4A4A'), spaceAfter=10))
    
    lp = os.path.join(settings.BASE_DIR, 'core/static/core/images/logo.jpg')
    if os.path.exists(lp):
        try:
            logo = Image(lp, width=1.5*inch, height=0.75*inch)
            logo.hAlign = TA_CENTER
            elements.append(logo)
        except:
            pass
    
    elements.append(Paragraph("DISTRIVALE S.A.", styles['CompanyName']))
    elements.append(Paragraph("Tu proyecto en puerta. Sin recargo.", styles['Slogan']))
    elements.append(Spacer(1, 0.2*inch))
    
    elements.append(Paragraph(f"ESTADO DE CUENTA", styles['CenteredTitle']))
    elements.append(Paragraph(f"Cliente: {cliente.nombre}", styles['Normal']))
    elements.append(Paragraph(f"Contacto: {cliente.contacto or 'No registrado'}", styles['Normal']))
    elements.append(Spacer(1, 0.2*inch))
    
    data = [['Fecha', 'Descripción', 'Debe', 'Haber', 'Saldo']]
    
    for m in movimientos:
        data.append([
            m['fecha'].strftime('%d/%m/%Y'),
            m['descripcion'],
            f"${m['debe']:.2f}" if m['debe'] > 0 else '',
            f"${m['haber']:.2f}" if m['haber'] > 0 else '',
            f"${m['saldo']:.2f}"
        ])
    
    data.append(['', 'TOTALES:', f"${total_ventas:.2f}", f"${total_abonos:.2f}", f"${saldo_actual:.2f}"])
    
    tabla = Table(data, colWidths=[1*inch, 2.5*inch, 1*inch, 1*inch, 1*inch])
    tabla.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#F15A24')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,0), 10),
        ('GRID', (0,0), (-1,-2), 1, colors.lightgrey),
        ('BACKGROUND', (-4,-1), (-1,-1), colors.HexColor('#F15A24')),
        ('TEXTCOLOR', (-4,-1), (-1,-1), colors.whitesmoke),
        ('FONTNAME', (-4,-1), (-1,-1), 'Helvetica-Bold'),
    ]))
    
    elements.append(tabla)
    
    elements.append(Spacer(1, 0.2*inch))
    elements.append(Paragraph(f"Resumen:", styles['Heading3']))
    elements.append(Paragraph(f"Total Ventas a Crédito: ${total_ventas:.2f}", styles['Normal']))
    elements.append(Paragraph(f"Total Abonos Recibidos: ${total_abonos:.2f}", styles['Normal']))
    elements.append(Paragraph(f"SALDO ACTUAL: ${saldo_actual:.2f}", styles['Heading3']))
    
    doc.build(elements)
    return response


# ============================================
# CATÁLOGO PÚBLICO (SIN LOGIN)
# ============================================
def catalogo_publico(request):
    productos = Producto.objects.all().order_by('categoria', 'descripcion')
    categorias = Producto.objects.values_list('categoria', flat=True).distinct().order_by('categoria')
    categorias = [c for c in categorias if c]
    whatsapp_number = "584247096223"
    context = {
        'productos': productos,
        'categorias': categorias,
        'whatsapp_number': whatsapp_number,
    }
    return render(request, 'core/catalogo_publico.html', context)

def catalogo_publico_por_categoria(request, categoria):
    productos = Producto.objects.filter(categoria=categoria).order_by('descripcion')
    categorias = Producto.objects.values_list('categoria', flat=True).distinct().order_by('categoria')
    categorias = [c for c in categorias if c]
    whatsapp_number = "584247096223"
    context = {
        'productos': productos,
        'categorias': categorias,
        'categoria_actual': categoria,
        'whatsapp_number': whatsapp_number,
    }
    return render(request, 'core/catalogo_publico.html', context)

def catalogo_publico_buscar(request):
    query = request.GET.get('q', '')
    if query:
        productos = Producto.objects.filter(descripcion__icontains=query).order_by('descripcion')
    else:
        productos = Producto.objects.none()
    categorias = Producto.objects.values_list('categoria', flat=True).distinct().order_by('categoria')
    categorias = [c for c in categorias if c]
    whatsapp_number = "584247096223"
    context = {
        'productos': productos,
        'categorias': categorias,
        'query': query,
        'whatsapp_number': whatsapp_number,
    }
    return render(request, 'core/catalogo_publico.html', context)


# ============================================
# LISTA DE PRECIOS PARA VENDEDORES
# ============================================
@login_required
def lista_precios(request):
    """Página de lista de precios para vendedores"""
    productos = Producto.objects.all().order_by('categoria', 'descripcion')
    categorias = Producto.objects.values_list('categoria', flat=True).distinct().order_by('categoria')
    categorias = [c for c in categorias if c]
    
    # Obtener tasas de cambio
    try:
        tasa_cop = TasasCambio.objects.get(moneda='COP').tasa
    except TasasCambio.DoesNotExist:
        tasa_cop = 0
    try:
        tasa_bs = TasasCambio.objects.get(moneda='BS').tasa
    except TasasCambio.DoesNotExist:
        tasa_bs = 0
    
    # Buscar por nombre
    query = request.GET.get('q', '')
    if query:
        productos = productos.filter(descripcion__icontains=query)
    
    # Filtrar por categoría
    categoria_filtro = request.GET.get('categoria', '')
    if categoria_filtro:
        productos = productos.filter(categoria=categoria_filtro)
    
    context = {
        'productos': productos,
        'categorias': categorias,
        'categoria_actual': categoria_filtro,
        'query': query,
        'tasa_cop': tasa_cop,
        'tasa_bs': tasa_bs,
        'hoy': timezone.now(),
    }
    return render(request, 'core/lista_precios.html', context)

@login_required
def lista_precios_pdf(request):
    """Exportar lista de precios a PDF"""
    productos = Producto.objects.all().order_by('categoria', 'descripcion')
    
    # Obtener tasas de cambio
    try:
        tasa_cop = TasasCambio.objects.get(moneda='COP').tasa
    except TasasCambio.DoesNotExist:
        tasa_cop = 0
    try:
        tasa_bs = TasasCambio.objects.get(moneda='BS').tasa
    except TasasCambio.DoesNotExist:
        tasa_bs = 0
    
    # Crear respuesta PDF
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="lista_precios_distrivale.pdf"'
    
    doc = SimpleDocTemplate(response, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
    elements = []
    styles = getSampleStyleSheet()
    
    # Estilos personalizados
    styles.add(ParagraphStyle(name='CenteredTitle', parent=styles['Heading1'], alignment=TA_CENTER, spaceAfter=20, textColor=colors.HexColor('#F15A24'), fontSize=18))
    styles.add(ParagraphStyle(name='CompanyName', parent=styles['Normal'], alignment=TA_CENTER, fontSize=14, textColor=colors.HexColor('#4A4A4A'), spaceAfter=5))
    styles.add(ParagraphStyle(name='Slogan', parent=styles['Normal'], alignment=TA_CENTER, fontSize=10, textColor=colors.HexColor('#F15A24'), spaceAfter=10))
    styles.add(ParagraphStyle(name='LeftAlign', parent=styles['Normal'], alignment=TA_LEFT, fontSize=9))
    
    # Logo
    lp = os.path.join(settings.BASE_DIR, 'core/static/core/images/logo.jpg')
    if os.path.exists(lp):
        try:
            logo = Image(lp, width=1.5*inch, height=0.75*inch)
            logo.hAlign = TA_CENTER
            elements.append(logo)
        except:
            pass
    
    elements.append(Paragraph("DISTRIVALE S.A.", styles['CompanyName']))
    elements.append(Paragraph("Tu proyecto en puerta. Sin recargo.", styles['Slogan']))
    elements.append(Paragraph("LISTA DE PRECIOS", styles['CenteredTitle']))
    elements.append(Paragraph(f"Fecha: {timezone.now().strftime('%d/%m/%Y %H:%M')}", styles['Normal']))
    elements.append(Paragraph(f"Tasas: 1 USD = {tasa_cop:,.0f} COP | 1 USD = {tasa_bs:,.0f} Bs", styles['Normal']))
    elements.append(Spacer(1, 0.3*inch))
    
    # Tabla de productos
    data = [['Código', 'Producto', 'Categoría', 'USD', 'COP', 'Bs']]
    
    for p in productos:
        precio_usd = float(p.precio_venta)
        precio_cop = precio_usd * float(tasa_cop) if tasa_cop else 0
        precio_bs = precio_usd * float(tasa_bs) if tasa_bs else 0
        
        data.append([
            str(p.id),
            p.descripcion[:40],
            p.categoria[:20] if p.categoria else '-',
            f"${precio_usd:.2f}",
            f"${precio_cop:,.0f}" if precio_cop > 0 else '-',
            f"{precio_bs:,.0f} Bs" if precio_bs > 0 else '-'
        ])
    
    tabla = Table(data, colWidths=[0.7*inch, 2.8*inch, 1*inch, 0.8*inch, 1.2*inch, 1*inch])
    tabla.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#F15A24')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,0), 10),
        ('GRID', (0,0), (-1,-1), 0.5, colors.lightgrey),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    
    elements.append(tabla)
    
    doc.build(elements)
    return response