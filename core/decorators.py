from django.shortcuts import redirect
from django.contrib import messages

def vendedor_required(view_func):
    """Decorador para permitir acceso solo a vendedores y administradores"""
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        
        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)
        
        if hasattr(request.user, 'vendedor'):
            return view_func(request, *args, **kwargs)
        
        messages.error(request, 'No tienes permisos para acceder a esta página')
        return redirect('inicio')
    return wrapper

def admin_required(view_func):
    """Decorador para permitir acceso solo a administradores y superusuarios"""
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        
        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)
        
        messages.error(request, 'No tienes permisos de administrador')
        return redirect('inicio')
    return wrapper