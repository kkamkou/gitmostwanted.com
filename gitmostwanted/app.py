from os import environ

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from gitmostwanted.services import \
    celery_dtq as service_celery, csrf as service_csrf, db as service_db, log as service_log, \
    sentry as service_sentry

env = environ.get('GMW_APP_ENV', 'production').capitalize()

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app)  # https is terminated by traefik
app.config.from_object('gitmostwanted.config.Config' + env)
app.config.from_envvar('GMW_APP_SETTINGS', silent=True)
app.config.from_prefixed_env(prefix='GMW')

# sessions are signed with this key, a known one allows forging any user's session
if app.config['ENVIRONMENT'] == 'production' and \
        app.config['SECRET_KEY'] in (None, '', 'secret_key'):
    raise RuntimeError('SECRET_KEY must be set to a random value in production')

service_sentry.register(app)
service_csrf.instance(app)

celery = service_celery.instance(app)
db = service_db.instance(app)
log = service_log.instance(app)

log.info("Environment used: %s", app.config.get('ENVIRONMENT'))

del environ, Flask, ProxyFix, service_celery, service_csrf, service_db, service_log, service_sentry
