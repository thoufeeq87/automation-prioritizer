from django.urls import path

from . import views

app_name = 'analyzer'
urlpatterns = [
    path('', views.new_analysis, name='new'),
    path('history/', views.history, name='history'),
    path('<int:pk>/', views.detail, name='detail'),
]
