from django.urls import path
from .views import case_summary_view,creation_context_view,create_case_view,creation_request_view,assignment_context_view,assignment_view,assignment_request_view,board_view

urlpatterns=[path('board/',board_view,name='crm-board'),
    path('cases/<int:case_id>/assignment-context/',assignment_context_view,name='crm-assignment-context'),
    path('cases/<int:case_id>/assignment/',assignment_view,name='crm-assignment'),
    path('cases/<int:case_id>/assignment-requests/<uuid:request_id>/',assignment_request_view,name='crm-assignment-request'),
    path('cases/<int:case_id>/',case_summary_view,name='crm-case-summary'),
    path('clients/<int:client_id>/creation-context/',creation_context_view,name='crm-creation-context'),
    path('cases/',create_case_view,name='crm-case-create'),
    path('creation-requests/<uuid:request_id>/',creation_request_view,name='crm-creation-request')]
