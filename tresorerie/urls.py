from django.contrib import admin
from django.urls import path
from tresorerie.views import home_view, logout_view
from administrateur.views import (
    admin_dashboard_view,
    ajouter_caisse,
    journal_view,
    modifier_caisse,
    restaurer_caisse,
    ocr_photo,
    supprimer_caisse,
)
from utilisateur.views import user_dashboard_view
from .views import login_view

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', home_view, name='home'),
    path('dashboard/admin/', admin_dashboard_view, name='admin_dashboard'),  # Dashboard admin
    path('dashboard/', user_dashboard_view, name='user_dashboard'),  # Dashboard utilisateur
    path('logout/', logout_view, name='logout'),
    path('caisse/ajouter/', ajouter_caisse, name='ajouter_caisse'),
    path('caisse/modifier/', modifier_caisse, name='modifier_caisse'),
    path('caisse/supprimer/', supprimer_caisse, name='supprimer_caisse'),
    path('caisse/restaurer/', restaurer_caisse, name='restaurer_caisse'),
    path('journal/', journal_view, name='journal_operations'),
    path('caisse/ocr/', ocr_photo, name='ocr_photo'),
]
