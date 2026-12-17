"""Coverage-guided fuzzing for the default arrival and departure dates."""

import sys
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import atheris

with atheris.instrument_imports():
    from qixing.catalog import CatalogQuery
    from qixing.storage import Database


def main():
    with TemporaryDirectory() as folder:
        database = Database(Path(folder) / "dates.db")
        database.initialize()
        catalog = CatalogQuery(database)

        @atheris.instrument_func
        def check(data):
            if not data:
                return
            offset = int.from_bytes(data[:3], "little") % date.max.toordinal()
            today = date.max - timedelta(days=offset)
            arrival, departure = catalog.suggested_dates(today)
            assert date.min <= arrival < departure <= date.max
            assert 1 <= (departure - arrival).days <= 2
            assert arrival >= today or today == date.max

        atheris.Setup(sys.argv, check)
        atheris.Fuzz()


if __name__ == "__main__":
    main()
