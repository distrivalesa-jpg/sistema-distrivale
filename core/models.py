# -*- coding: utf-8 -*-
from django.db import models
from django.utils import timezone

class Vendedor(models.Model):
    nombre = models.CharField(max_length=200)
    contacto = models.CharField(max_length=200, blank=True)
    comision_porcentaje = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    activo = models.BooleanField(default=True)
    fecha_registro = models.DateTimeField(default=timezone.now)
    user = models.OneToOneField('auth.User', on_delete=models.CASCADE, null=True, blank=True, related_name='vendedor')
    
    class Meta:
        app_label = 'core'
    
    def __str__(self):
        return f"{self.nombre} ({self.comision_porcentaje}%)"

class Producto(models.Model):
    codigo_barras = models.CharField(max_length=50, unique=True, blank=True, null=True)
    descripcion = models.CharField(max_length=200)
    categoria = models.CharField(max_length=100, blank=True)
    stock_actual = models.IntegerField(default=0)
    stock_minimo = models.IntegerField(default=5)
    costo = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    margen_ganancia = models.DecimalField(max_digits=5, decimal_places=2, default=30)
    precio_venta = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    imagen = models.ImageField(upload_to='productos/', blank=True, null=True)
    
    class Meta:
        app_label = 'core'
    
    def calcular_precio_venta(self):
        return self.costo * (1 + self.margen_ganancia / 100)
    
    def save(self, *args, **kwargs):
        if not self.precio_venta or self.precio_venta == 0:
            self.precio_venta = self.calcular_precio_venta()
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"{self.descripcion} - ${self.precio_venta}"

class Cliente(models.Model):
    nombre = models.CharField(max_length=200)
    contacto = models.CharField(max_length=200, blank=True)
    saldo_credito = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    limite_credito = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Límite de crédito para este cliente (0 = sin límite)")
    fecha_registro = models.DateTimeField(default=timezone.now)
    
    class Meta:
        app_label = 'core'
    
    def __str__(self):
        return self.nombre

class Venta(models.Model):
    METODOS_PAGO = [
        ('EFECTIVO', 'Efectivo'),
        ('CREDITO', 'Credito'),
        ('TARJETA', 'Tarjeta'),
        ('TRANSFERENCIA', 'Transferencia'),
    ]
    
    cliente = models.ForeignKey(Cliente, on_delete=models.SET_NULL, null=True, blank=True)
    vendedor = models.ForeignKey(Vendedor, on_delete=models.SET_NULL, null=True, blank=True)
    fecha = models.DateTimeField(default=timezone.now)
    fecha_registro = models.DateTimeField(default=timezone.now)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    metodo_pago = models.CharField(max_length=20, choices=METODOS_PAGO, default='EFECTIVO')
    comision_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    es_credito = models.BooleanField(default=False, help_text="Marcar si esta venta es a crédito")
    
    class Meta:
        app_label = 'core'
        ordering = ['-fecha']
    
    def calcular_comision(self):
        if self.vendedor:
            total_float = float(self.total)
            comision_float = float(self.vendedor.comision_porcentaje)
            return total_float * (comision_float / 100)
        return 0
    
    def save(self, *args, **kwargs):
        self.comision_total = self.calcular_comision()
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"Venta #{self.id} - {self.fecha.strftime('%d/%m/%Y')}"

class DetalleVenta(models.Model):
    venta = models.ForeignKey(Venta, on_delete=models.CASCADE, related_name='detalles')
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.IntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    
    class Meta:
        app_label = 'core'
    
    def subtotal(self):
        return self.cantidad * self.precio_unitario

class Abono(models.Model):
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='abonos')
    fecha = models.DateTimeField(default=timezone.now)
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    observacion = models.CharField(max_length=200, blank=True, help_text="Ej: Abono a factura #101, Pago semanal, etc.")
    venta = models.ForeignKey(Venta, on_delete=models.SET_NULL, null=True, blank=True, help_text="Venta específica a la que se aplica este abono (opcional)")
    
    class Meta:
        app_label = 'core'
        ordering = ['-fecha']
    
    def __str__(self):
        return f"Abono de ${self.monto} - {self.cliente.nombre} - {self.fecha.strftime('%d/%m/%Y')}"

class Cotizacion(models.Model):
    numero = models.CharField(max_length=20, unique=True)
    cliente = models.ForeignKey(Cliente, on_delete=models.SET_NULL, null=True, blank=True)
    vendedor = models.ForeignKey(Vendedor, on_delete=models.SET_NULL, null=True, blank=True)
    fecha = models.DateTimeField(default=timezone.now)
    valido_hasta = models.DateField(null=True, blank=True)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    
    class Meta:
        app_label = 'core'
    
    def __str__(self):
        return f"COT-{self.numero} - {self.fecha.strftime('%d/%m/%Y')}"

class DetalleCotizacion(models.Model):
    cotizacion = models.ForeignKey(Cotizacion, on_delete=models.CASCADE, related_name='detalles')
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.IntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    
    class Meta:
        app_label = 'core'
    
    def subtotal(self):
        return self.cantidad * self.precio_unitario

class TasasCambio(models.Model):
    """Tasas de cambio para conversión de monedas"""
    MONEDAS = [
        ('COP', 'Peso Colombiano'),
        ('BS', 'Bolívar'),
    ]
    moneda = models.CharField(max_length=10, choices=MONEDAS, unique=True)
    tasa = models.DecimalField(max_digits=12, decimal_places=2, default=0, help_text="Valor de 1 USD en esta moneda")
    actualizado = models.DateTimeField(auto_now=True)
    
    class Meta:
        app_label = 'core'
        verbose_name_plural = "Tasas de cambio"
    
    def __str__(self):
        return f"1 USD = {self.tasa} {self.moneda}"