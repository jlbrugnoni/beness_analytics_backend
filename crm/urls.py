from django.urls import path
from .views import completed_view,reopen_view,reopen_request_view,freshness_view,purchase_review_view,purchase_review_request_view,case_summary_view,creation_context_view,create_case_view,creation_request_view,assignment_context_view,assignment_view,assignment_request_view,board_view,contact_context_view,contact_history_view,record_contact_view,contact_request_view,close_case_view,close_request_view

urlpatterns=[path('completed/',completed_view,name='crm-completed'),
    path('cases/<int:case_id>/reopen/',reopen_view,name='crm-reopen'),
    path('cases/<int:case_id>/reopen-requests/<uuid:request_id>/',reopen_request_view,name='crm-reopen-request'),
    path('freshness/',freshness_view,name='crm-freshness'),
    path('cases/<int:case_id>/purchase-review/',purchase_review_view,name='crm-purchase-review'),
    path('cases/<int:case_id>/purchase-review-requests/<uuid:request_id>/',purchase_review_request_view,name='crm-purchase-review-request'),
    path('cases/<int:case_id>/close/',close_case_view,name='crm-case-close'),
    path('cases/<int:case_id>/close-requests/<uuid:request_id>/',close_request_view,name='crm-close-request'),
    path('cases/<int:case_id>/contact-context/',contact_context_view,name='crm-contact-context'),
    path('cases/<int:case_id>/history/',contact_history_view,name='crm-contact-history'),
    path('cases/<int:case_id>/contacts/',record_contact_view,name='crm-contact-record'),
    path('cases/<int:case_id>/contact-requests/<uuid:request_id>/',contact_request_view,name='crm-contact-request'),
    path('board/',board_view,name='crm-board'),
    path('cases/<int:case_id>/assignment-context/',assignment_context_view,name='crm-assignment-context'),
    path('cases/<int:case_id>/assignment/',assignment_view,name='crm-assignment'),
    path('cases/<int:case_id>/assignment-requests/<uuid:request_id>/',assignment_request_view,name='crm-assignment-request'),
    path('cases/<int:case_id>/',case_summary_view,name='crm-case-summary'),
    path('clients/<int:client_id>/creation-context/',creation_context_view,name='crm-creation-context'),
    path('cases/',create_case_view,name='crm-case-create'),
    path('creation-requests/<uuid:request_id>/',creation_request_view,name='crm-creation-request')]
