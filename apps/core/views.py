from django.http import HttpResponse


def healthz(request):
    """Liveness probe for Docker/Coolify. Deliberately does not touch the database."""
    return HttpResponse('ok', content_type='text/plain')
