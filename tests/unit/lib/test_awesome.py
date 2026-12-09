import importlib.util
from datetime import datetime
from pathlib import Path
from unittest import TestCase

from gitmostwanted.app import db
from gitmostwanted.lib.awesome import is_awesome_list
from gitmostwanted.models.repo import Repo, RepoTopics

# samples are real repositories (name, language, topics) as reported by the GitHub API
LISTS = (
    ('awesome', None, ['awesome', 'awesome-list', 'lists']),
    ('awesome-python', 'Python', ['awesome', 'awesome-list']),
    ('awesome-go', 'Go', ['awesome', 'awesome-list']),
    ('Awesome-Hacking', None, ['awesome']),
    ('awesome-selfhosted', None, []),  # trending import, topics are not loaded yet
    ('my-tools', None, ['awesome-list']),
)
PROJECTS = (
    ('awesome', 'Lua', ['awesomewm']),  # awesomeWM, a window manager
    ('awesome-typescript-loader', 'TypeScript', []),
    ('Font-Awesome', 'JavaScript', ['fontawesome']),
    ('public-apis', 'Python', ['list', 'lists']),
)


def migration():
    path = next(Path('migration/versions').glob('f3b8d4e0c2a5_*.py'))
    spec = importlib.util.spec_from_file_location('awesome_migration', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LibAwesomeTestCase(TestCase):
    def test_detect_lists(self):
        for name, language, topics in LISTS:
            self.assertTrue(is_awesome_list(name, language, topics), name)

    def test_ignore_projects(self):
        for name, language, topics in PROJECTS:
            self.assertFalse(is_awesome_list(name, language, topics), name)

    def test_migration_backfill_matches_rule(self):
        db.create_all()
        samples = LISTS + PROJECTS
        for i, (name, language, topics) in enumerate(samples, 1):
            db.session.add(Repo(
                id=900 + i, name=name, full_name='o/' + name, language=language,
                html_url='https://example.com', created_at=datetime.now(),
                topics=[RepoTopics(title=t) for t in topics]
            ))
        db.session.commit()

        db.session.execute(db.text(migration().BACKFILL))
        db.session.commit()

        for i, (name, language, topics) in enumerate(samples, 1):
            self.assertEqual(
                db.session.get(Repo, 900 + i).awesome, is_awesome_list(name, language, topics),
                (name, language)
            )
        RepoTopics.query.filter(RepoTopics.repo_id > 900).delete()
        Repo.query.filter(Repo.id > 900).delete()
        db.session.commit()
