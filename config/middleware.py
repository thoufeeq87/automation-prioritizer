"""Dev-only helper for running behind code-server's /proxy/<port>/ path.

code-server strips the prefix from incoming requests and, for redirects, prepends it again to
any `Location` header that starts with "/". Django (with FORCE_SCRIPT_NAME) already emits the
prefix, so without this the browser is sent to /proxy/8000/proxy/8000/... and gets a 404.
HTML links keep the prefix; only the redirect Location is made prefix-free.
"""
from django.conf import settings


class StripProxyPrefixFromRedirects:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        prefix = settings.FORCE_SCRIPT_NAME
        if prefix and response.has_header('Location'):
            location = response['Location']
            if location == prefix or location.startswith(prefix + '/'):
                response['Location'] = location[len(prefix):] or '/'
        return response
