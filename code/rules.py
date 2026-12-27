from decimal import Decimal, InvalidOperation


def cents(value):
    try:
        amount = Decimal(str(value)) * 100
        if amount.is_finite() and amount > 0 and amount == amount.to_integral_value():
            return int(amount)
    except InvalidOperation:
        pass
    return None


def check(fields, order):
    if not fields.get('purchase_order'):
        return 'MISSING_PO'
    if not order:
        return 'UNKNOWN_PO'
    if not fields.get('invoice_id') or fields.get('vendor_id') != order['vendor_id']:
        return 'CHECK_IDENTITY'
    if fields.get('currency') != 'BRL' or cents(fields.get('total')) != order['cents']:
        return 'AMOUNT_MISMATCH'
    return 'MATCH'
