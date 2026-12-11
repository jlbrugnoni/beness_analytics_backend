"""Follow-up relevance is distinct from the calendar's monthly cohort."""


MEMBER_REASONS = {
    'new_member', 'retained_member', 'reactivated_member',
    'not_renewed_attending_paid', 'not_renewed_attending_unpaid',
    'not_renewed_inactive', 'not_renewed_unknown',
}


def classification_reason(row):
    if row['category'] == 'not_renewed':
        return 'not_renewed_' + (row['membership']['not_renewed_activity']['status'] or 'unknown')
    return row['category']


def followup_classification(row, baseline, trial_day, purchase, as_of):
    monthly = classification_reason(row)
    result = {'reason': monthly, 'monthly_reason': monthly, 'reason_context': 'monthly_classification'}
    if baseline != 'trial':
        historical = row.get('_followup_history') if baseline and baseline != 'other' else None
        if historical:
            result.update(reason=historical['reason'], reason_context='last_meaningful_status',
                          situation_month=historical['month'])
        return result
    if not trial_day:
        return result
    source = row['membership']['source_purchase']
    if monthly in MEMBER_REASONS and source and source['date'] <= as_of.isoformat():
        return result
    if purchase and purchase['sale_date'] >= trial_day:
        historical = row.get('_followup_history')
        if historical:
            return {**result, 'reason': historical['reason'], 'reason_context': 'last_meaningful_status',
                    'situation_month': historical['month']}
        if monthly in ('trial', 'other') or monthly in MEMBER_REASONS:
            result.update(reason='new_member' if purchase['pricing_option__track_retention'] else 'new_non_member',
                          reason_context='trial_purchase')
        return result
    return {**result, 'reason': 'trial', 'reason_context': 'trial_pending_purchase'}

