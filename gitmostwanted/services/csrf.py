from flask_wtf.csrf import CSRFProtect


def instance(app):
    """:rtype: CSRFProtect"""
    return CSRFProtect(app)
