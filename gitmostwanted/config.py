# pylint: disable=C1001
class Config:
    ENVIRONMENT = 'development'

    # Custom
    DEBUG_FILE = '/tmp/gmw.log'

    # Application related
    REPOSITORY_WORTH_MAX = 10
    REPOSITORY_WORTH_SOLID = 6
    REPOSITORY_WORTH_DEFAULT = 3
    REPOSITORY_STARS_MIN = 100

    # Flask
    DEBUG = True
    PERMANENT_SESSION_LIFETIME = 1209600  # 14 days
    SECRET_KEY = ''
    SESSION_COOKIE_SAMESITE = 'Lax'
    TESTING = False

    # SQLAlchemy
    SQLALCHEMY_ECHO = False
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # CSRF: the token lives as long as the session, otherwise tabs older than an hour can't post
    WTF_CSRF_TIME_LIMIT = None

    # Oauth
    GITHUB_AUTH = None
    GITHUB_OAUTH = {}


class ConfigDevelopment(Config):
    SQLALCHEMY_TRACK_MODIFICATIONS = True
    SQLALCHEMY_ECHO = True


class ConfigTesting(Config):
    ENVIRONMENT = 'testing'

    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    GITHUB_AUTH = ('Test', '')
    SECRET_KEY = 'testing'  # noqa
    TESTING = True
    WTF_CSRF_ENABLED = False


class ConfigProduction(Config):
    ENVIRONMENT = 'production'

    DEBUG = False
    SEND_FILE_MAX_AGE_DEFAULT = 2592000  # 30 days, the assets are versioned with ?v=
    SESSION_COOKIE_SECURE = True

