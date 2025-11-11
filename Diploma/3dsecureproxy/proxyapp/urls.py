from django.urls import path, include
from . import views

urlpatterns = [
    path('', views.command_list, name='command_list'),
    path('confirm/<int:pk>/', views.confirm_command, name='confirm_command'),
]