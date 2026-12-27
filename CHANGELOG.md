# Changelog

## Unreleased

### Fixed
- `BEGIN` and `COMMIT` work in Postgres and MySQL files. Before, every statement was saved as it ran, so a file that failed partway kept its earlier changes, such as an emptied table.

### Changed
- A file that starts a transaction and never commits it is an error, and its changes are undone.
- A sqlite file that starts a transaction is an error before anything runs. Before, it failed at `COMMIT` with its changes already saved.

## 3.5.0

### Added
- Linux and Mac support, started in 3.4.1. Paths use the system's own separator, and the menu no longer needs a Windows-only module. `.bat` steps still need Windows.
- The menu is sorted by name.

### Fixed
- `python -m zetl.run` runs the ETL you name. In 3.3.7 to 3.4.1 it always used a test folder.
- The Postgres and MySQL import programs start again. They had an indentation error from 3.3.8 to 3.4.1.
- The package holds only code. Earlier releases also packed sample data, local databases, logs and saved connection files.
- `WithTruncate` is read from its own parameter. Before, giving `False` still deleted the rows in the table.
- The parameter works again, as `<ARGV1>` or `SCRIPT{ARGV1}`.
- SQL on the same line as a comment is no longer dropped, and semicolons inside quotes no longer split a statement.
- Postgres steps use `DB_SCHEMA`.
- A name that doesn't exist is an error. Before, nothing ran and zetl reported success.
- `python -m zetl.run` lists the ETLs in a new folder.
- Renamed and deleted files are noticed.
- The log keeps the start of an error message, the exact SQL, and only the output of its own step.
- Global variables are kept in zetl's own database, so they no longer ask for a database name.
- `zetl.menu` accepts wrong keys, returns after a failed ETL, and installs what it needs.
- Folder names with spaces work.

### Changed
- Two files with the same number are an error. Before, one of them was skipped without a message.
- Python steps use the same Python as zetl, not the one `py` starts.
- Each Postgres or MySQL file uses one connection, so temporary tables last until the end of the file.
- `WITH`, `SHOW`, `EXPLAIN` and `RETURNING` show their results.
- Needs the current sqlitedave, postgresdave, mysqldave and schemawizard packages.

### Other
- The license is GPL v3 throughout. The package details said MIT and the LICENSE file said GPL v2.
- New README, examples and tests.
