def is_awesome_list(name: str, language, topics) -> bool:
    """
    "Awesome" lists are curated collections of links, not projects (#249).
    The `awesome-list` topic is decisive; a name starting with "awesome" needs a second signal,
    so projects like awesomeWM or awesome-typescript-loader are not matched.
    """
    topics = set(topics or [])
    if 'awesome-list' in topics:
        return True
    return (name or '').lower().startswith('awesome') and ('awesome' in topics or not language)
