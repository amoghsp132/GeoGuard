"""Uniform API error bodies: every error carries an `error` string for the UI."""

from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """DRF errors always carry an `error` string the frontend can display."""
    response = exception_handler(exc, context)
    if response is None:
        return None
    data = response.data
    if isinstance(data, dict) and 'error' not in data:
        if 'detail' in data:
            message = str(data['detail'])
        else:
            parts = []
            for field, value in data.items():
                text = value[0] if isinstance(value, list) and value else value
                parts.append(f'{field}: {text}' if field != 'non_field_errors' else str(text))
            message = '; '.join(parts) or 'Request failed.'
        response.data = {**data, 'error': message}
    elif isinstance(data, list):
        response.data = {'error': '; '.join(str(item) for item in data), 'errors': data}
    return response
