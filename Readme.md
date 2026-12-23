![CI](https://github.com/kkamkou/gitmostwanted.com/workflows/CI/badge.svg)
[![Code Climate](https://codeclimate.com/github/kkamkou/gitmostwanted.com/badges/gpa.svg)](https://codeclimate.com/github/kkamkou/gitmostwanted.com)
[![Coverage Status](https://coveralls.io/repos/github/kkamkou/gitmostwanted.com/badge.svg?branch=HEAD)](https://coveralls.io/github/kkamkou/gitmostwanted.com?branch=HEAD)
[![0pdd](https://www.0pdd.com/svg?name=kkamkou/gitmostwanted.com)](https://www.0pdd.com/p?name=kkamkou/gitmostwanted.com)

<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/lockup-dark.svg">
    <img src="docs/logo/lockup.svg" alt="gitmostwanted" height="80">
  </picture>
</h1>

Advanced explore of github.com. Our goal is to highlight the most interesting repositories and exclude others. You can find some concepts in the [Wiki](https://github.com/kkamkou/gitmostwanted.com/wiki).

## Terminology & Categories

| Category / Badge             | Meaning                                                                                                                       |
|:-----------------------------|:------------------------------------------------------------------------------------------------------------------------------|
| **Wanted**                   | The default order of Top: by worth, then by activity relative to popularity (forks, watchers and recent activity per star).   |
| **Growing** (`promising`)    | Repositories with enough recent activity compared with the others. The "Momentum" filter.                                     |
| **Proven** (`solid`)         | High-worth repositories that have achieved sustained credibility (`worth >= 6`). The "Track record" filter.                   |
| **Up-and-coming** (`rising`) | Repositories above the default worth, but not proven yet (`worth` 4 or 5).                                                    |
| **Cooling** (`hopeless`)     | Repositories in the bottom 11% by activity, or without any signal.                                                            |
| **Mature** (3+ months)       | Repositories with at least 3 monthly activity measurements. Only mature repositories are listed in Top.                       |
| **List**                     | "Awesome" lists: curated collections of links rather than projects. Hidden in Top unless "Awesome lists" are shown.           |

**Worth** starts at 3, is capped at 10 and changes with every monthly activity measurement. A measurement is ranked against
the repositories measured in the previous 60 days: the bottom 11% loses 1, falling 20+ points below the repository's own
median rank of its previous 12 measurements loses 1, a rank of 42 or more gains 1. Near-zero values carry no signal and
change nothing: since 2025-05-23 GH Archive misses most event types ([gharchive.org#310](https://github.com/igrigorik/gharchive.org/issues/310)),
so absolute values are not comparable over time. See `gitmostwanted/lib/worth.py`.

If you would like to help the project, please consider these topics:
- GMW uses [Google BigQuery](https://cloud.google.com/bigquery/pricing) and the service is **pretty** expensive.
- GMW is located on a private machine.

## Run (Python3)

```bash
# export PYTHONPATH="`pwd`:${PYTHONPATH}"
cp instance.cfg.distr /path/to/instance.cfg
export GMW_APP_SETTINGS=/path/to/instance.cfg
export GMW_APP_ENV=development  # production is the default
python gitmostwanted/web.py
```

## Tests

```bash
export GMW_APP_ENV=testing
pip install -r requirements-dev.txt
pytest
# pytest --cov gitmostwanted
```

## Docker
Run it two times as the first time **it'll fail** (see: #224). Default port is `5000`.

```bash
cp instance.cfg.distr instance.cfg
# modify instance.cfg if needed
```

### Non-persistent
```bash
[sudo] docker-compose up --detach
```

### Persistent variant
```bash
# modify paths and envs in docker-compose-persistent.yml
[sudo] docker-compose \
    -f docker-compose.yml -f docker-compose-persistent.yml up --detach
```

## Backup tools
```bash
# gitmostwantedcom-gmw_db-1 - docker image tag for the db instance
# gitmostwantedcom_default - the network of the db docker instance
[sudo] docker run --rm --link gitmostwantedcom-gmw_db-1:db --network=gitmostwantedcom_default -p 8081:8080 adminer
```

## Contribution
- Fork this repo.
- Modify the source code and create a new Pull Request.
- Please follow [these code standards](https://github.com/amontalenti/elements-of-python-style).
