"""Conservative service classification; no source mutation or product-ID exceptions."""
import re
import unicodedata


def normalized(value):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD', value or '')
                           if not unicodedata.combining(c)).casefold().split())


def service_kind(option):
    if option.service_category and option.service_category.site_id != option.site_id:
        return None, 'cross_site_service_category'
    if option.track_retention and option.is_trial_class:
        return None, 'conflicting_membership_trial_flags'
    if option.track_retention:
        return ('membership', None) if not option.performance_kind else (None, 'membership_kind_conflict')
    if option.is_trial_class:
        return 'trial', None
    if option.performance_kind:
        return (option.performance_kind, None) if option.performance_kind in {'group_package', 'group_single', 'private', 'massage'} else (None, 'invalid_service_kind')
    category = normalized(option.service_category.name if option.service_category else '')
    name = normalized(option.name)
    if re.search(r'\b(membresia|membership)\b', name):
        return None, 'membership_flag_missing'
    if 'masaj' in category or 'massage' in category:
        return 'massage', None
    if 'privad' in category or 'private' in category:
        return 'private', None
    group_categories = {'clases grupales de pilates', 'pilates', 'paquetes', 'packages',
                        'group classes', 'membresias', 'memberships'}
    if category not in group_categories:
        return None, 'service_kind_missing'
    if re.match(r'^(clase (suelta|extra)|single class|drop[ -]?in|ses[s]?ion unica|free class|cumpleanos)\b', name):
        return 'group_single', None
    if category in {'paquetes', 'packages'} or re.match(r'^(bono|pack|paquete|summer flex pass|flex pass|\d+ clases?)\b', name):
        return 'group_package', None
    return None, 'single_or_package_unresolved'


def attendance_kind(visit):
    if visit.service_category and visit.service_category.site_id != visit.site_id:
        return None
    # Appointment/service evidence takes precedence over a pack's generic label.
    text = normalized(' '.join([visit.visit_type or '', visit.type_name or '',
                               visit.service_category.name if visit.service_category else '']))
    massage = 'masaj' in text or 'massage' in text
    private = 'privad' in text or 'private' in text
    if massage and private:
        return None
    return 'massage' if massage else 'private' if private else 'group'
