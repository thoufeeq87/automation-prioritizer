from django.http import HttpResponse
from django.shortcuts import render


def home(request):
    return render(request, 'core/home.html')


def healthz(request):
    """Liveness probe for Docker/Coolify. Deliberately does not touch the database."""
    return HttpResponse('ok', content_type='text/plain')
