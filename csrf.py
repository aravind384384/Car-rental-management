"""Minimal CSRF protection: one random token per session, checked on every unsafe request.

Forms include it as a hidden `csrf_token` field (see the `csrf_field()` template global);
fetch() calls send it in the `X-CSRFToken` header (read from <meta name="csrf-token">).
"""
import hmac
import secrets

from flask import abort, flash, redirect, request, session, url_for
from markupsafe import Markup

SAFE_METHODS = {'GET', 'HEAD', 'OPTIONS', 'TRACE'}


def get_token():
    token = session.get('_csrf')
    if not token:
        token = session['_csrf'] = secrets.token_urlsafe(32)
    return token


def csrf_field():
    return Markup(f'<input type="hidden" name="csrf_token" value="{get_token()}">')


def _valid(sent):
    expected = session.get('_csrf')
    return bool(sent and expected) and hmac.compare_digest(sent, expected)


def init_app(app):
    app.jinja_env.globals.update(csrf_token=get_token, csrf_field=csrf_field)

    @app.before_request
    def check_csrf():
        if request.method in SAFE_METHODS or app.config.get('TESTING_NO_CSRF'):
            return None
        sent = request.form.get('csrf_token') or request.headers.get('X-CSRFToken')
        if _valid(sent):
            return None
        if request.is_json:
            return {"success": False, "message": "Your session expired. Please refresh the page."}, 400
        if request.endpoint is None:
            abort(400)
        flash("Your session expired or the form was out of date. Please try again.", "error")
        return redirect(request.referrer or url_for('index'))
