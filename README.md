# zetl

A simple ETL framework. Put numbered SQL, Python and Windows bat files in a folder, and zetl runs them in order and logs each step.

SQL can run on sqlite, Postgres or MySQL. zetl keeps its own list of steps and its log in a sqlite file, so there is no database server to set up.

### Install

Python 3.7 or later is required. zetl runs on Windows, Linux and Mac, but `.bat` files only run on Windows.

```
pip install zetl
```

### Make an ETL

An ETL is a folder inside `zetl_scripts`. Its files are named `number.activity.extension`, where the number is different for each file and the extension is `sql`, `ddl`, `py` or `bat`:

```
zetl_scripts\demo1\1.hello.py
zetl_scripts\demo1\2.something.sql
zetl_scripts\demo1\3.hello.bat
```

Other files are ignored. There are ETLs to copy in [examples](https://github.com/daveskura/zetl/tree/main/examples/zetl_scripts).

### Run it

Go to the folder that holds `zetl_scripts`. On Linux and Mac, the command may be `python3`:

```
python -m zetl.run                                 list the ETLs
python -m zetl.run demo1                           run one
python -m zetl.run demo1 something                 run one with a parameter
python -m zetl.menu                                pick one from a menu
python -m zetl.view demo1                          show its steps without running them
python -m zetl.zetl_this_folder C:\any\folder      run the numbered files in any folder
python -m zetl.zetl_this_file anything.sql         run one file
```

If a step fails, zetl stops there and returns an error code.

From Python:

```python
from zetl.run import zetl

zetl().proper_run('demo1')
```

### Settings in a SQL file

SQL runs on `local_sqlite_db`, zetl's sqlite file, unless a comment in the file says otherwise:

```sql
/*
DB_TYPE   = Postgres
SHOWQUERY = False
ARGV1     = used when no parameter is given
*/

SELECT '<ARGV1>' as parameter;
```

| Setting | What it does |
|---|---|
| `DB_TYPE` | `Postgres` or `MySQL`. Uses your saved default connection, or asks for one. |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_SCHEMA`, `DB_USERNAME`, `DB_USERPWD` | Connect with these instead. Don't share a file that has a password in it. |
| `SHOWQUERY` | `False` to leave the SQL out of the output |
| `ARGV1` | A default for the parameter, which replaces `<ARGV1>` and `SCRIPT{ARGV1}` |
| `gblvar_name = value` | Saves a value for later steps |
| `Use Global Variables = gblvar_name` | Lets this file use `SCRIPT{gblvar_name}` |

Each file keeps one Postgres or MySQL connection, so temporary tables last until the end of the file. Each statement is saved as it runs, unless the file starts a transaction with `BEGIN` or `START TRANSACTION`. Then nothing is saved until `COMMIT`, and an error undoes it all. MySQL saves by itself when a statement such as `CREATE TABLE` or `TRUNCATE` runs.

Sqlite steps have no transactions or temporary tables: each statement is saved as it runs on a connection of its own.

### The log

Each step is recorded in the `z_log` table in `local_sqlite_db`, with its output, row count and any error. The `view_log` example shows the latest rows. The log holds the SQL that ran and the rows it returned, so treat it as private if your data is.

### Import and export

There are three programs each for `sqlite`, `postgres` and `mysql`:

```
python -m zetl.sqlite_import people.csv people          load a csv file, creating the table if needed
python -m zetl.sqlite_import people.csv people True     replace the rows that are there
python -m zetl.sqlite_export people people.csv ,        save a table
python -m zetl.sqlite_extract "SELECT * FROM people" people.csv ,     save a query
```

Without a delimiter, the files are separated by tabs.

### More

- [Changelog](https://github.com/daveskura/zetl/blob/main/CHANGELOG.md)

### License

GNU General Public License v3. See [LICENSE](https://github.com/daveskura/zetl/blob/main/LICENSE).
