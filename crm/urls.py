from django.urls import path
from .views import case_summary_view

urlpatterns=[path('cases/<int:case_id>/',case_summary_view,name='crm-case-summary')]
