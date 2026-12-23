import re


class RepoFullName:
    pattern = (
        r'^(?:(?:https?://)?(?:www\.)?github\.com/)?'
        r'([a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?/'
        r'(?!\.+(?:\.git)?/?$)[a-zA-Z0-9._-]{1,100}?)'
        r'(?:\.git)?/?$'
    )

    def __init__(self, name: str):
        match = re.match(self.pattern, (name or '').strip())
        if match is None:
            raise ValueError('The repository name or URL is not valid')
        self.__name = match.group(1)

    def __str__(self):
        return self.__name
