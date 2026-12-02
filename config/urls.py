from django.conf import settings
from django.contrib import admin
from django.contrib.staticfiles.views import serve as serve_static
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('apps.accounts.urls')),
    path('analyze/', include('apps.analyzer.urls')),
    path('', include('apps.core.urls')),
]

if settings.DEBUG and settings.FORCE_SCRIPT_NAME:
    # Dev only. Behind a prefix-stripping proxy, runserver's own static handler never sees
    # the prefixed path, so serve /static/... (already stripped) through the normal URLconf.
    urlpatterns.append(path('static/<path:path>', serve_static, {'insecure': True}))
