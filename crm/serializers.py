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


class ActualContactTime(serializers.DateTimeField):
    def to_internal_value(self,value):
        import re
        if not isinstance(value,str) or not re.search(r'(Z|[+-]\d{2}:\d{2})$',value):
            raise serializers.ValidationError('Include the actual contact timezone offset.')
        result=super().to_internal_value(value)
        if not 1900<=result.year<=2100:raise serializers.ValidationError('Select a valid actual contact date.')
        return result


class ContactRecordSerializer(serializers.Serializer):
    request_id=serializers.UUIDField()
    expected_revision=serializers.IntegerField(min_value=1,max_value=2**63-1)
    channel=serializers.ChoiceField(choices=['call','whatsapp','sms','email','in_person','other'])
    direction=serializers.ChoiceField(choices=['inbound','outbound'])
    outcome=serializers.ChoiceField(choices=['awaiting_reply','contacted','no_answer','interested','not_interested','already_bought','wrong_contact','do_not_contact','other'])
    next_step=serializers.ChoiceField(choices=['schedule','preserve','await_confirmation','restrict','close'])
    activity_id=serializers.IntegerField(required=False,allow_null=True,min_value=1,max_value=2**63-1,default=None)
    occurred_at=ActualContactTime()
    notes=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')
    contact_date=serializers.DateField(required=False,allow_null=True,default=None)
    contact_time=serializers.TimeField(required=False,allow_null=True,default=None)
    review_date=serializers.DateField(required=False,allow_null=True,default=None)
    purchase_note=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')
    change_note=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')
    closure_outcome=serializers.ChoiceField(choices=['purchased_renewed','followup_completed','not_interested','unable_to_contact','created_by_mistake','do_not_contact'],required=False,allow_null=True,default=None)
    closure_note=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')
    purchase_id=serializers.IntegerField(required=False,allow_null=True,min_value=1,max_value=2**63-1,default=None)

    def to_internal_value(self,data):
        if not isinstance(data,Mapping):raise serializers.ValidationError('Provide an interaction object.')
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({key:'This field is not accepted.' for key in sorted(unknown)})
        return super().to_internal_value(data)

    def validate(self,data):
        if data['outcome']=='awaiting_reply' and (data['channel'] not in ['whatsapp','email','sms'] or data['direction']!='outbound' or data['next_step'] not in ['preserve','schedule']):
            raise serializers.ValidationError('Awaiting reply requires an outgoing message and preserving or scheduling the next action.')
        if data['outcome'] in ['other','do_not_contact'] and not data['notes'].strip():raise serializers.ValidationError({'notes':'Explain this outcome.'})
        if data['next_step']=='schedule' and data['contact_date'] is None:raise serializers.ValidationError({'contact_date':'Schedule the next contact.'})
        if data['next_step']=='await_confirmation' and (data['review_date'] is None or not data['purchase_note'].strip()):raise serializers.ValidationError('Provide a review date and purchase report.')
        if data['next_step']=='close':
            if data['closure_outcome'] is None:raise serializers.ValidationError({'closure_outcome':'Choose a closure outcome.'})
            if data['closure_outcome']=='purchased_renewed' and data['purchase_id'] is None:raise serializers.ValidationError({'purchase_id':'Select imported purchase evidence.'})
            if data['closure_outcome']!='purchased_renewed' and not data['closure_note'].strip():raise serializers.ValidationError({'closure_note':'Explain the closure.'})
        elif data['closure_outcome'] is not None or data['closure_note'] or data['purchase_id'] is not None:
            raise serializers.ValidationError('Closure details require the close next step.')
        return data

    def service_payload(self):
        return {key:value for key,value in self.validated_data.items() if key!='request_id'}


class CaseCloseSerializer(serializers.Serializer):
    request_id=serializers.UUIDField()
    expected_revision=serializers.IntegerField(min_value=1,max_value=2**63-1)
    outcome=serializers.ChoiceField(choices=['purchased_renewed','followup_completed','not_interested','unable_to_contact','created_by_mistake','do_not_contact'])
    note=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')
    purchase_id=serializers.IntegerField(required=False,allow_null=True,min_value=1,max_value=2**63-1,default=None)

    def to_internal_value(self,data):
        if not isinstance(data,Mapping):raise serializers.ValidationError('Provide a closure object.')
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({key:'This field is not accepted.' for key in sorted(unknown)})
        return super().to_internal_value(data)

    def validate(self,data):
        if data['outcome']=='purchased_renewed' and data['purchase_id'] is None:raise serializers.ValidationError({'purchase_id':'Select imported purchase evidence.'})
        if data['outcome']!='purchased_renewed' and (not data['note'].strip() or data['purchase_id'] is not None):raise serializers.ValidationError('Explain the closure and omit purchase evidence for this outcome.')
        return data


class PurchaseReviewSerializer(serializers.Serializer):
    request_id=serializers.UUIDField()
    expected_revision=serializers.IntegerField(min_value=1,max_value=2**63-1)
    action=serializers.ChoiceField(choices=['postpone','resume'])
    note=serializers.CharField(max_length=10000)
    review_date=serializers.DateField(required=False,allow_null=True,default=None)
    contact_date=serializers.DateField(required=False,allow_null=True,default=None)
    contact_time=serializers.TimeField(required=False,allow_null=True,default=None)

    def to_internal_value(self,data):
        if not isinstance(data,Mapping):raise serializers.ValidationError('Provide a review object.')
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({key:'This field is not accepted.' for key in sorted(unknown)})
        return super().to_internal_value(data)

    def validate(self,data):
        if data['action']=='postpone' and (data['review_date'] is None or data['contact_date'] is not None or data['contact_time'] is not None):
            raise serializers.ValidationError('Select only the new review date when postponing.')
        if data['action']=='resume' and (data['contact_date'] is None or data['review_date'] is not None):
            raise serializers.ValidationError('Select the next contact date when resuming.')
        return data


class CaseReopenSerializer(serializers.Serializer):
    request_id=serializers.UUIDField()
    expected_revision=serializers.IntegerField(min_value=1,max_value=2**63-1)
    contact_date=serializers.DateField()
    contact_time=serializers.TimeField(required=False,allow_null=True,default=None)
    note=serializers.CharField(max_length=10000,allow_blank=False)
    assigned_to_id=serializers.IntegerField(required=False,allow_null=True,min_value=1,max_value=2**63-1)

    def to_internal_value(self,data):
        if not isinstance(data,Mapping):raise serializers.ValidationError('Provide a reopening object.')
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({key:'This field is not accepted.' for key in sorted(unknown)})
        return super().to_internal_value(data)


class StudioWorkflowSerializer(serializers.Serializer):
    request_id=serializers.UUIDField()
    expected_revision=serializers.IntegerField(min_value=0,max_value=2**31-1)
    shared_mode=serializers.BooleanField()

    def to_internal_value(self,data):
        if not isinstance(data,Mapping):raise serializers.ValidationError('Provide a settings object.')
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({key:'This field is not accepted.' for key in sorted(unknown)})
        return super().to_internal_value(data)


class ContactReplySerializer(serializers.Serializer):
    request_id=serializers.UUIDField()
    expected_revision=serializers.IntegerField(min_value=1,max_value=2**63-1)
    activity_id=serializers.IntegerField(min_value=1,max_value=2**63-1)
    outcome=serializers.ChoiceField(choices=['contacted','no_answer','interested','not_interested','already_bought','wrong_contact','do_not_contact','other'])
    response_notes=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')
    change_note=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')
    next_step=serializers.ChoiceField(choices=['preserve','schedule','await_confirmation','restrict'],default='preserve')
    contact_date=serializers.DateField(required=False,allow_null=True,default=None)
    contact_time=serializers.TimeField(required=False,allow_null=True,default=None)
    review_date=serializers.DateField(required=False,allow_null=True,default=None)
    purchase_note=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')

    def to_internal_value(self,data):
        if not isinstance(data,Mapping):raise serializers.ValidationError('Provide a response object.')
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({key:'This field is not accepted.' for key in sorted(unknown)})
        return super().to_internal_value(data)

    def validate(self,data):
        if data['next_step']=='schedule' and data['contact_date'] is None:
            raise serializers.ValidationError({'contact_date':'Choose the next interaction date.'})
        if data['next_step']!='schedule' and (data['contact_date'] is not None or data['contact_time'] is not None):
            raise serializers.ValidationError('Contact dates require the schedule next step.')
        if data['outcome'] in ['other','do_not_contact'] and not data['response_notes'].strip():
            raise serializers.ValidationError({'response_notes':'Explain this outcome.'})
        return data

    def service_payload(self):
        return {key:value for key,value in self.validated_data.items() if key!='request_id'}


class ReasonUpdateSerializer(serializers.Serializer):
    request_id=serializers.UUIDField()
    expected_revision=serializers.IntegerField(min_value=1,max_value=2**63-1)
    target_reason=serializers.ChoiceField(choices=['trial','not_renewed_attending_paid','not_renewed_attending_unpaid','not_renewed_inactive','not_renewed_unknown','new_non_member','retained_non_member','abandoned_non_member','returning_other_non_member','new_member','retained_member','reactivated_member','other'])
    source_version=serializers.RegexField(r'^[0-9a-f]{64}$')
    note=serializers.CharField(required=False,allow_blank=True,max_length=10000,default='')

    def to_internal_value(self,data):
        if not isinstance(data,Mapping):raise serializers.ValidationError('Provide a reason-update object.')
        unknown=set(data)-set(self.fields)
        if unknown:raise serializers.ValidationError({key:'This field is not accepted.' for key in sorted(unknown)})
        return super().to_internal_value(data)

    def service_payload(self):return {key:value for key,value in self.validated_data.items() if key!='request_id'}
