from collections.abc import Mapping
from rest_framework import serializers


class CaseCreateSerializer(serializers.Serializer):
    request_id=serializers.UUIDField()
    client_id=serializers.IntegerField(min_value=1,max_value=2**63-1)
    studio_id=serializers.IntegerField(min_value=1,max_value=2**63-1)
    opening_month=serializers.RegexField(r'^(19\d{2}|20\d{2}|2100)-(0[1-9]|1[0-2])$')
    preview_token=serializers.CharField(max_length=4096,trim_whitespace=False)
    contact_date=serializers.DateField()
    contact_time=serializers.TimeField(required=False,allow_null=True,default=None)
    assigned_to_id=serializers.IntegerField(required=False,allow_null=True,min_value=1,max_value=2**63-1,default=None)
    note=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')

    def to_internal_value(self,data):
        if not isinstance(data,Mapping):raise serializers.ValidationError('Provide a creation object.')
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({key:'This field is not accepted.' for key in sorted(unknown)})
        return super().to_internal_value(data)

    def service_payload(self):
        return {key:(value+'-01' if key=='opening_month' else value)
            for key,value in self.validated_data.items() if key!='request_id'}


class CaseAssignmentSerializer(serializers.Serializer):
    request_id=serializers.UUIDField()
    action=serializers.ChoiceField(choices=['claim','assign'])
    expected_revision=serializers.IntegerField(min_value=1,max_value=2**63-1)
    assigned_to_id=serializers.IntegerField(required=False,allow_null=True,min_value=1,max_value=2**63-1)
    note=serializers.CharField(required=False,allow_blank=True,max_length=10000)

    def to_internal_value(self,data):
        if not isinstance(data,Mapping):raise serializers.ValidationError('Provide an assignment object.')
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({key:'This field is not accepted.' for key in sorted(unknown)})
        return super().to_internal_value(data)

    def validate(self,data):
        if data['action']=='claim' and ('assigned_to_id' in data or 'note' in data):
            raise serializers.ValidationError('A claim cannot select another employee or include assignment fields.')
        if data['action']=='assign':
            if 'assigned_to_id' not in data:raise serializers.ValidationError({'assigned_to_id':'Select an employee or explicitly choose Unassigned.'})
            data.setdefault('note','')
        return data

    def service_payload(self):
        return {key:value for key,value in self.validated_data.items() if key not in ('request_id','action')}
