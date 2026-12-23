import sentry_sdk
from celery.signals import celeryd_init
from flask import Flask
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.flask import FlaskIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration


def register(app: Flask):
    """
    The SDK holds one client per process, so each process reports to its own DSN:
    the web process uses SENTRY_IO['flask'], the celery worker SENTRY_IO['celery'].
    """
    if 'SENTRY_IO' not in app.config:
        return

    def init(key: str):
        conf = app.config['SENTRY_IO'].get(key)
        if not conf:
            return
        sentry_sdk.init(
            dsn=conf['dsn'],
            integrations=[FlaskIntegration(), CeleryIntegration(), SqlalchemyIntegration()],
            **{
                'environment': app.config['ENVIRONMENT'],
                'debug': app.config['DEBUG'],
                'data_collection': {'stack_frame_variables': False},  # they contain GitHub tokens
                **conf.get('configuration', {})
            }
        )

    init('flask')
    celeryd_init.connect(lambda **_: init('celery'), weak=False)
