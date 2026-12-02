from django.conf import settings
from django.contrib import admin
from django.contrib.staticfiles.views import serve as serve_static
from django.urls import include, path, reverse_lazy

# Every route lives under settings.URL_PREFIX ("tools" by default):
#   /tools/                              catalogue (index page)
#   /tools/automation-idea-generator/    the live tool (one app per live tool, mounted at its slug)
#   /tools/admin/  /tools/accounts/  /tools/healthz/  /tools/static/
# Coming-soon tools have no route, so their URLs return 404.

# The admin's "View site" link defaults to "/", which is outside the prefix.
admin.site.site_url = reverse_lazy('tools:index')

app_urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('apps.accounts.urls')),
    path('automation-idea-generator/', include('apps.analyzer.urls')),
    path('', include('apps.core.urls')),
    path('', include('apps.tools.urls')),
]

if settings.DEBUG and settings.FORCE_SCRIPT_NAME:
    # Dev only. Behind a prefix-stripping proxy, runserver's own static handler never sees
    # the prefixed path, so serve static files through the normal URLconf instead.
    app_urlpatterns.append(path('static/<path:path>', serve_static, {'insecure': True}))

urlpatterns = [path(f'{settings.URL_PREFIX}/' if settings.URL_PREFIX else '', include(app_urlpatterns))]
