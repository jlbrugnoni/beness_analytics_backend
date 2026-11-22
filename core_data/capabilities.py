OPERATIONAL_CAPABILITIES = (
    "can_view_money", "can_upload_data", "can_edit_data", "can_reset_data",
    "can_manage_users", "can_view_admin_logs",
)

FINANCE_CAPABILITIES = (
    "can_view_finance", "can_import_finance", "can_import_finance_migration", "can_reopen_finance", "can_edit_finance",
    "can_reconcile_finance", "can_manage_finance_settings",
    "can_close_finance_periods", "can_export_finance",
    "can_view_finance_bank_accounts", "can_view_sensitive_finance",
)

CLIENT_CAPABILITIES = (
    'can_view_schedule',
    'can_view_data',
    'can_view_manual',

    'can_view_client_dashboard',
    'can_view_client_profiles',
    'can_export_client_data',
)

DASHBOARD_CAPABILITIES = (
    'can_view_monthly_dashboard',
    'can_view_weekly_dashboard',
    'can_view_attendance_dashboard',
    'can_view_occupancy_dashboard',
    'can_view_retention_dashboard',
    'can_view_conversion_dashboard',
    'can_view_revenue_dashboard',
    'can_view_client_rankings',
    'can_view_weekly_report',
)

CRM_CAPABILITIES = (
    'can_view_followup_cases',
    'can_view_client_interactions',
    'can_contact_clients',
    'can_view_other_cases',
    'can_record_other_case_interactions',
    'can_manage_other_case_activities',
    'can_create_followup_cases',
    'can_claim_followup_cases',
    'can_assign_followup_cases',
    'can_transfer_followup_cases',
    'can_close_own_followup_cases',
    'can_close_other_followup_cases',
    'can_reopen_followup_cases',
    'can_close_do_not_contact_cases',
    'can_remove_do_not_contact',
    'can_view_cross_studio_confirmation',
    'can_update_followup_reason',
    'can_manage_followup_settings',
)

FEATURE_CAPABILITIES = CLIENT_CAPABILITIES + DASHBOARD_CAPABILITIES + CRM_CAPABILITIES
ALL_CAPABILITIES = OPERATIONAL_CAPABILITIES + FINANCE_CAPABILITIES + FEATURE_CAPABILITIES

CAPABILITY_REQUIREMENTS = {'can_export_client_data': {'all_of': ['can_view_client_dashboard'], 'any_of': []},
 'can_view_revenue_dashboard': {'all_of': ['can_view_money'], 'any_of': []},
 'can_view_followup_cases': {'all_of': ['can_view_client_profiles'], 'any_of': []},
 'can_view_client_interactions': {'all_of': ['can_view_client_profiles'], 'any_of': []},
 'can_remove_do_not_contact': {'all_of': ['can_view_client_profiles'], 'any_of': []},
 'can_contact_clients': {'all_of': ['can_view_followup_cases', 'can_view_client_interactions'],
                         'any_of': []},
 'can_view_other_cases': {'all_of': ['can_view_followup_cases'], 'any_of': []},
 'can_record_other_case_interactions': {'all_of': ['can_contact_clients', 'can_view_other_cases'],
                                        'any_of': []},
 'can_update_followup_reason': {'all_of': ['can_view_followup_cases'], 'any_of': []},
 'can_manage_other_case_activities': {'all_of': ['can_view_other_cases'], 'any_of': []},
 'can_create_followup_cases': {'all_of': ['can_view_client_dashboard', 'can_view_followup_cases'],
                               'any_of': []},
 'can_claim_followup_cases': {'all_of': ['can_contact_clients'], 'any_of': []},
 'can_assign_followup_cases': {'all_of': ['can_view_followup_cases'], 'any_of': []},
 'can_transfer_followup_cases': {'all_of': ['can_view_followup_cases'], 'any_of': []},
 'can_close_own_followup_cases': {'all_of': ['can_view_followup_cases'], 'any_of': []},
 'can_close_other_followup_cases': {'all_of': ['can_view_followup_cases'], 'any_of': []},
 'can_reopen_followup_cases': {'all_of': ['can_view_followup_cases'], 'any_of': []},
 'can_view_cross_studio_confirmation': {'all_of': ['can_view_followup_cases'], 'any_of': []},
 'can_close_do_not_contact_cases': {'all_of': ['can_view_followup_cases'],
                                    'any_of': ['can_close_own_followup_cases',
                                               'can_close_other_followup_cases']}}


def evaluate_capabilities(granted, *, active=True):
    """Resolve prerequisites after combining grants; never manufacture a grant."""
    effective = {}
    visiting = set()
    def resolve(name):
        if name in effective:
            return effective[name]
        if name in visiting:
            raise ValueError("Cyclic capability requirements")
        visiting.add(name)
        requirements = CAPABILITY_REQUIREMENTS.get(name, {})
        result = bool(active and granted.get(name))
        if result:
            result = all(resolve(n) for n in requirements.get("all_of", []))
            alternatives = requirements.get("any_of", [])
            result = result and (not alternatives or any(resolve(n) for n in alternatives))
        visiting.remove(name)
        effective[name] = bool(result)
        return effective[name]
    for name in ALL_CAPABILITIES:
        resolve(name)
    blocked = {}
    for name in ALL_CAPABILITIES:
        if granted.get(name) and not effective[name]:
            req = CAPABILITY_REQUIREMENTS.get(name, {})
            blocked[name] = {
                "inactive": not active,
                "all_of": [n for n in req.get("all_of", []) if not effective[n]],
                "any_of": req.get("any_of", []) if req.get("any_of") and not any(effective[n] for n in req["any_of"]) else [],
            }
    return effective, blocked
