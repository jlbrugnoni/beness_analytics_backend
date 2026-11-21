from django.urls import path
from .views import case_summary_view,creation_context_view,create_case_view,creation_request_view

urlpatterns=[path('cases/<int:case_id>/',case_summary_view,name='crm-case-summary'),
    path('clients/<int:client_id>/creation-context/',creation_context_view,name='crm-creation-context'),
    path('cases/',create_case_view,name='crm-case-create'),
    path('creation-requests/<uuid:request_id>/',creation_request_view,name='crm-creation-request')]
