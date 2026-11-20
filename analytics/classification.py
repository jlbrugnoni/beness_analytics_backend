"""Reusable business classifications; independent of HTTP, users and database reads."""
def membership_transition(current_member, previous_member, historical_member):
    if current_member and previous_member:
        return "retained"
    if current_member:
        return "reactivated" if historical_member else "new"
    return "not_renewed" if previous_member else None


def post_expiration_activity(paid_count, unpaid_count):
    return "attending_paid" if paid_count else "attending_unpaid" if unpaid_count else "inactive"
