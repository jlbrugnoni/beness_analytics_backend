"""Tax-inclusive expense annotations, independent of tax-credit eligibility.

Store only user inputs. Compute monetary outputs from the current source total so
source corrections cannot leave a stale, apparently exact net amount behind.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from rest_framework import serializers

TAX_FIELDS = ('tax_mode', 'tax_rate', 'tax_manual_amount', 'tax_credit_override')
TAX_MODES = [('unknown', 'Not specified'), ('no_tax', 'No tax'),
             ('rate', 'Percentage included in total'), ('manual', 'Manual tax amount')]
CENT = Decimal('0.01')


class ExpenseTaxInput(serializers.Serializer):
    tax_credit_override = serializers.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal('0'), allow_null=True, required=False)
    tax_mode = serializers.ChoiceField(choices=TAX_MODES, required=False)
    tax_rate = serializers.DecimalField(max_digits=7, decimal_places=4, min_value=Decimal('0.0001'),
                                       max_value=Decimal('100'), allow_null=True, required=False)
    tax_manual_amount = serializers.DecimalField(max_digits=18, decimal_places=2,
                                                min_value=Decimal('0'), allow_null=True, required=False)


def inputs(item):
    return {'tax_origin':item.tax_origin,'tax_credit_override':str(item.tax_credit_override) if item.tax_credit_override is not None else None,'tax_mode': item.tax_mode, 'tax_rate': str(item.tax_rate) if item.tax_rate is not None else None,
            'tax_manual_amount': str(item.tax_manual_amount) if item.tax_manual_amount is not None else None}


def normalize(direction, kind, gross, before, values):
    """Validate inputs only through the existing locked assignment/entry writers."""
    supplied = {key: values[key] for key in TAX_FIELDS if key in values}
    mode = supplied.get('tax_mode', before.get('tax_mode', 'unknown'))
    if direction != 'debit' or kind != 'expense':
        if any(value is not None and value != 'unknown' for value in supplied.values()):
            raise serializers.ValidationError({'tax_mode': 'Tax entry applies to expenses only.'})
        # A deliberate type change must not retain an expense tax annotation.
        return {'tax_mode':'unknown','tax_rate':None,'tax_manual_amount':None,'tax_credit_override':None,'tax_origin':'unknown'} if before.get('tax_mode', 'unknown') != 'unknown' else {}
    if not supplied:
        return {}
    merged = {**before, **supplied}
    rate = merged.get('tax_rate') if mode == 'rate' else None
    manual = merged.get('tax_manual_amount') if mode == 'manual' else None
    for field, applicable in [('tax_rate', mode == 'rate'), ('tax_manual_amount', mode == 'manual')]:
        if supplied.get(field) is not None and not applicable:
            raise serializers.ValidationError({field: 'This value does not apply to the selected tax mode.'})
    if mode == 'rate' and rate is None:
        raise serializers.ValidationError({'tax_rate': 'Enter the percentage included in the total.'})
    if mode == 'manual' and manual is None:
        raise serializers.ValidationError({'tax_manual_amount': 'Enter the tax amount included in the total.'})
    if manual is not None and Decimal(str(manual)) > abs(Decimal(str(gross))):
        raise serializers.ValidationError({'tax_manual_amount': 'Tax cannot exceed the expense total.'})
    override=merged.get('tax_credit_override') if mode not in ('unknown','no_tax') else None
    result={'tax_mode':mode,'tax_rate':rate,'tax_manual_amount':manual,'tax_credit_override':override,'tax_origin':values.get('tax_origin','manual')}
    computed=breakdown({'direction':direction,'amount':str(gross)}, {'movement_kind':kind,**result})
    if override is not None and (computed['tax'] is None or Decimal(str(override))>Decimal(computed['tax'])):
        raise serializers.ValidationError({'tax_credit_override':'Credit cannot exceed the included tax.'})
    return result


def breakdown(source, values):
    """Unknown/invalid outputs are null, never a fabricated tax-free net result."""
    applicable = source.get('direction') == 'debit' and values.get('movement_kind', 'expense') in ('', 'expense', 'fee', 'extraordinary')
    result = {'status': 'unknown' if applicable else 'not_applicable', 'gross': None, 'net': None, 'tax': None}
    if not applicable:
        return result
    try:
        gross = abs(Decimal(str(source['amount'])))
        if not gross.is_finite():
            raise ValueError()
        result['gross'] = f'{gross:.2f}'
        mode = values.get('tax_mode', 'unknown')
        if mode == 'unknown':
            return result
        if mode == 'no_tax':
            tax = Decimal(0)
        elif mode == 'rate':
            rate = Decimal(str(values.get('tax_rate')))
            if not rate.is_finite() or not 0 < rate <= 100:
                raise ValueError()
            net = (gross / (1 + rate / 100)).quantize(CENT, rounding=ROUND_HALF_UP)
            tax = gross - net
        elif mode == 'manual':
            tax = Decimal(str(values.get('tax_manual_amount')))
            if not tax.is_finite() or not 0 <= tax <= gross:
                raise ValueError()
        else:
            raise ValueError()
        return {**result, 'status': 'complete', 'net': f'{gross-tax:.2f}', 'tax': f'{tax:.2f}'}
    except (KeyError, ValueError, InvalidOperation, TypeError):
        return {**result, 'status': 'invalid'}
