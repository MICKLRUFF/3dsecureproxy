"""
URL configuration for proxy project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.contrib.auth.views import LogoutView
from rest_framework import routers
from proxyapp.views import CommandViewSet
from proxyapp import views
from django.contrib.auth import views as auth_views

router = routers.DefaultRouter()
router.register(r'commands', CommandViewSet)

urlpatterns = [
    path('admin/', admin.site.urls),

    # Головна панель (dashboard)
    path('', views.command_list, name='dashboard'),

    # API маршрути
    path('api/', include('proxyapp.api_urls')),
    path("api/commands/<int:cmd_id>/confirm/", views.confirm_command_api, name="confirm_command_api"),

    # PLC налаштування
    path('update_plc_config/', views.update_plc_config, name='update_plc_config'),

    # 2FA маршрути
    path('2fa/enable/', views.enable_2fa, name='enable_2fa'),
    path('2fa/qr/', views.qr_code, name='qr_code'),
    path('2fa/verify/', views.verify_2fa, name='verify_2fa'),


    path("commands/<int:pk>/confirm/", views.confirm_command, name="confirm_command"),
    path('accounts/logout/', auth_views.LogoutView.as_view(next_page='/accounts/login/', http_method_names=['get','post']), name='logout'),
    path('accounts/login/', views.login_view, name='login'),
    path('accounts/login-2fa/', views.login_2fa, name='login_2fa'),


]