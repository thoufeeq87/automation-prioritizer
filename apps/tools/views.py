from django.shortcuts import render

from .models import Tool


def index(request):
    tools = list(Tool.objects.all())
    live = sum(t.is_live for t in tools)
    return render(request, 'tools/index.html', {
        'tools': tools, 'live_count': live, 'soon_count': len(tools) - live})
