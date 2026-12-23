from urllib.parse import urlparse


class Url:
    def __init__(self, url: str):
        url = url.strip()
        if url.find('://') == -1:
            url = '//' + url
        self.__url = urlparse(url, 'http')
        if self.__url.scheme not in ('http', 'https'):
            raise ValueError('The "{}" scheme is not supported'.format(self.__url.scheme))

    def __str__(self):
        return self.__url.geturl()


def is_same_host(url: str, host: str) -> bool:
    url = url.strip()
    # browsers read "////evil.com" as "//evil.com" and drop tabs and newlines
    if '\\' in url or url.startswith('//') or not url.isprintable():
        return False
    try:
        parts = urlparse(url)
    except ValueError:
        return False
    if parts.scheme or parts.netloc:
        return parts.scheme in ('http', 'https') and parts.netloc == host
    return True
