from unittest import TestCase, mock

from gitmostwanted.services import sentry


class ServicesSentryTestCase(TestCase):
    def _app(self, sentry_io=None):
        config = {'ENVIRONMENT': 'production', 'DEBUG': False}
        if sentry_io is not None:
            config['SENTRY_IO'] = sentry_io
        return mock.MagicMock(config=config)

    @mock.patch('gitmostwanted.services.sentry.celeryd_init')
    @mock.patch('gitmostwanted.services.sentry.sentry_sdk.init')
    def test_skip_without_configuration(self, fake_init, fake_signal):
        sentry.register(self._app())
        fake_init.assert_not_called()
        fake_signal.connect.assert_not_called()

    @mock.patch('gitmostwanted.services.sentry.celeryd_init')
    @mock.patch('gitmostwanted.services.sentry.sentry_sdk.init')
    def test_one_dsn_per_process(self, fake_init, fake_signal):
        sentry.register(self._app({
            'celery': {'dsn': 'https://celery@sentry.io/1', 'configuration': {'debug': True}},
            'sqlalchemy': {'dsn': 'https://ignored@sentry.io/2'},
            'flask': {'dsn': 'https://flask@sentry.io/3'}
        }))

        # web process: initialised once, with the flask DSN and every integration
        fake_init.assert_called_once()
        kwargs = fake_init.call_args.kwargs
        self.assertEqual(kwargs['dsn'], 'https://flask@sentry.io/3')
        self.assertEqual(kwargs['environment'], 'production')
        self.assertEqual(
            {type(i).__name__ for i in kwargs['integrations']},
            {'FlaskIntegration', 'CeleryIntegration', 'SqlalchemyIntegration'}
        )

        # celery worker: re-initialised with the celery DSN when the worker boots
        handler = fake_signal.connect.call_args.args[0]
        handler()
        self.assertEqual(fake_init.call_count, 2)
        kwargs = fake_init.call_args.kwargs
        self.assertEqual(kwargs['dsn'], 'https://celery@sentry.io/1')
        self.assertTrue(kwargs['debug'])

    @mock.patch('gitmostwanted.services.sentry.celeryd_init')
    @mock.patch('gitmostwanted.services.sentry.sentry_sdk.init')
    def test_partial_configuration(self, fake_init, fake_signal):
        sentry.register(self._app({'celery': {'dsn': 'https://celery@sentry.io/1'}}))
        fake_init.assert_not_called()
        fake_signal.connect.call_args.args[0]()
        self.assertEqual(fake_init.call_args.kwargs['dsn'], 'https://celery@sentry.io/1')
