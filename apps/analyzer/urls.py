from django.urls import path

from . import views

app_name = 'analyzer'
urlpatterns = [
    path('', views.history, name='history'),
    path('new/', views.new_analysis, name='new'),
    path('<int:pk>/', views.detail, name='detail'),
]
