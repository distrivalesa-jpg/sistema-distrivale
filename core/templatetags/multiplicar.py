# -*- coding: utf-8 -*-
from django import template

register = template.Library()

@register.filter
def multiply(value, arg):
    """Multiplica un valor por un argumento.
    
    Uso en template:
        {{ valor|multiply:arg }}
    """
    try:
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return 0

@register.filter
def divide(value, arg):
    """Divide un valor por un argumento.
    
    Uso en template:
        {{ valor|divide:arg }}
    """
    try:
        if float(arg) != 0:
            return float(value) / float(arg)
        return 0
    except (ValueError, TypeError):
        return 0

@register.filter
def formato_precio(value):
    """Formatea un número como precio.
    
    Uso en template:
        {{ valor|formato_precio }}
    """
    try:
        return f"${float(value):,.2f}"
    except (ValueError, TypeError):
        return "$0.00"