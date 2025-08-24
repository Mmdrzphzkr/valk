from django.conf import settings
from django.urls import path, re_path
from django.contrib import admin
from core import views as core_views
from django.contrib.sitemaps import views
from django.conf.urls import include

from django.conf.urls.static import static

urlpatterns = []

urlpatterns += [
    path('admin/', admin.site.urls),
]

urlpatterns += [
    path('accounts/', include('accounts.urls')),
    # re_path(r'(?P<pam_type>[\w-]+)/question/(?P<slug>[\w-]+)/?$', core_views.question_detail, name="question_detail"),
    
    path('pam_types/', core_views.pam_types, name="pam_types"),
    path('pam_type/<str:slug>/', core_views.pam_type, name="pam_type"),
    path('<str:pam_type>/resources/', core_views.get_pam_type_resources, name='get_pam_type_resources'),
    path('pam_types/create/', core_views.create_pam_type_internal, name='create_pam_type_internal'),
    path('<str:pam_type>/data_sources/', core_views.data_sources, name='data_sources'),
    
    path('api/v1/<str:pam_type>/answer/', core_views.api_answer, name='api-answer'),
]


urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
