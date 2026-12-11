"""Bulk, read-only comparisons of original reasons with responsible-studio status."""
from analytics.client_overview import studio_classifications
from .current_status import followup_classification


def board_status_changes(rows,studios):
    allowed={studio.pk for studio in studios}
    cases=list(rows.values('pk','client_id','responsible_studio_id','primary_reason','opening_snapshot','working_reason','reason_updated_studio_id','_local_today'))
    result={};comparable=[];days={}
    for case in cases:
        snapshot=case['opening_snapshot']
        origin=snapshot.get('origin_studio_id') if isinstance(snapshot,dict) else None
        visible=type(origin) is int and origin in allowed
        state='opening_unavailable' if not visible else 'different_studios' if origin!=case['responsible_studio_id'] else None
        result[case['pk']]={'changed':None,'state':state or 'current_unavailable'}
        if state:continue
        comparable.append(case);days[case['responsible_studio_id']]=case['_local_today']
    latest=studio_classifications([(c['client_id'],c['responsible_studio_id']) for c in comparable],studios,days)
    for case in comparable:
        row=latest.get((case['client_id'],case['responsible_studio_id']))
        if row is None:continue
        baseline=case['working_reason'] if case['working_reason'] and case['reason_updated_studio_id']==case['responsible_studio_id'] else case['primary_reason']
        trial_day,purchase=row['_trial_evidence']
        situation=followup_classification(row,baseline,trial_day,purchase,days[case['responsible_studio_id']])
        reason=situation['reason']
        changed=reason!=baseline
        result[case['pk']]={'changed':changed,'state':'different_category' if changed else 'same_category',
            'opening_reason':case['primary_reason'],'baseline_reason':baseline,'current_reason':reason,
            'monthly_reason':situation['monthly_reason'],'reason_context':situation['reason_context'],
            'month':days[case['responsible_studio_id']].strftime('%Y-%m')}
    return result
