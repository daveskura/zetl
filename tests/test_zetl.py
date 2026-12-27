"""
Run with: python -m pytest tests

Everything runs in temporary folders.  The Postgres tests are skipped unless ZETL_TEST_PGPORT
is the port of a throwaway Postgres server on this computer that accepts the user postgres.
"""
import os
import subprocess
import sys

import pytest

from zetl import csvtools, menu, run
from zetl.common import var
from zetl.sqltext import read_settings, split_sql, transaction_change

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'src')
PGPORT = os.environ.get('ZETL_TEST_PGPORT')

@pytest.fixture
def folder(tmp_path,monkeypatch):
	monkeypatch.chdir(tmp_path)
	(tmp_path / 'zetl_scripts').mkdir()
	return tmp_path

def add(folder,name,text,etl='etl1'):
	(folder / 'zetl_scripts' / etl).mkdir(exist_ok=True)
	(folder / 'zetl_scripts' / etl / name).write_text(text,encoding='utf-8')

def log(z):
	return list(z.zetldb.db.query('SELECT cmdfile,part,rowcount,script_output,script_error,cmd_to_run FROM z_log ORDER BY id'))

def command(folder,*args):
	env = dict(os.environ,PYTHONPATH=SRC)
	return subprocess.run([sys.executable,'-m'] + list(args),cwd=folder,env=env,capture_output=True,text=True,stdin=subprocess.DEVNULL,timeout=60)

# ---- reading sql

def test_split_keeps_sql_around_comments():
	assert split_sql('SELECT 1 /* one */ , 2; -- done; really\nSELECT 3') == ['SELECT 1   , 2','SELECT 3']

def test_split_leaves_quoted_text_alone():
	assert split_sql("SELECT 'a;b -- c /* d', \"x;y\"; SELECT 'it''s;'") == ["SELECT 'a;b -- c /* d', \"x;y\"","SELECT 'it''s;'"]

def test_split_mysql():
	assert split_sql("SELECT 'it\\'s;', 5--3; # don't\nSELECT /*+ hint */ 2",'MySQL') == ["SELECT 'it\\'s;', 5--3","SELECT /*+ hint */ 2"]

def test_split_postgres():
	body = "CREATE FUNCTION f() RETURNS int AS $x$ BEGIN; RETURN 1; END; $x$ LANGUAGE plpgsql"
	assert split_sql(body + "; SELECT E'\\';', '\\'; /* a /* b */ c; */ SELECT $1",'Postgres') == [body,"SELECT E'\\';', '\\'",'SELECT $1']

def test_split_sqlite_trigger():
	trigger = 'CREATE TRIGGER t AFTER INSERT ON a BEGIN DELETE FROM b; DELETE FROM c; END'
	assert split_sql(trigger + '; SELECT 1') == [trigger,'SELECT 1']

def test_split_unfinished_text():
	for sql in ("SELECT 'a",'/* a','--','$$a','SELECT "'):
		for db_type in ('','MySQL','Postgres'):
			split_sql(sql,db_type)

def test_settings_come_only_from_comments():
	settings, saved, used = read_settings("/*\nDB_TYPE = MySQL\nDB_USERPWD = a=b;c\ngblvar_x = 1\nUse Global Variables = gblvar_y, gblvar_z\n*/\nUPDATE t SET\nDB_NAME = 'no'")
	assert (settings['DB_TYPE'],settings['DB_USERPWD'],settings['DB_NAME']) == ('MySQL','a=b;c','')
	assert saved == {'gblvar_x':'1'}
	assert used == ['gblvar_y','gblvar_z']

# ---- running

def test_run_sql_and_log(folder):
	add(folder,'1.make.sql',"CREATE TABLE a (n int);\nINSERT INTO a VALUES (1),(2);")
	add(folder,'2.show.sql',"WITH x AS (SELECT * FROM a) SELECT n, 'it''s?' AS t FROM x;")
	z = run.zetl()
	z.proper_run('etl1')
	rows = log(z)
	assert [row[:3] for row in rows] == [('1.make.sql',1,0),('1.make.sql',2,0),('2.show.sql',1,2)]
	assert rows[2][3] == "n,t\n1,it's?\n2,it's?\n"
	assert "'it''s?'" in rows[2][5]
	assert z.get_current_activity() == 'idle'

def test_steps_run_in_number_order(folder):
	for step in (10,9,1):
		add(folder,str(step) + '.a.sql','SELECT ' + str(step))
	z = run.zetl()
	z.proper_run('etl1')
	assert [row[0] for row in log(z)] == ['1.a.sql','9.a.sql','10.a.sql']

def test_parameter(folder):
	add(folder,'1.p.sql',"/*\nARGV1 = usual\nARGV2 = two\n*/\nSELECT '<ARGV1>' as a, 'SCRIPT{ARGV1}' as b, 'SCRIPT{ARGV2}' as c")
	z = run.zetl()
	z.proper_run('etl1','given')
	z.proper_run('etl1')
	assert [row[3] for row in log(z)] == ['a,b,c\ngiven,given,two\n','a,b,c\nusual,usual,two\n']

def test_global_variables(folder):
	add(folder,'1.set.sql',"/*\ngblvar_who=O'Brien = me\n*/")
	add(folder,'2.use.sql','/*\nUse Global Variables = gblvar_who\n*/\nSELECT "SCRIPT{gblvar_who}" as w')
	z = run.zetl()
	z.proper_run('etl1')
	assert log(z)[0][3] == "w\nO'Brien = me\n"
	assert var().get_global_variable('gblvar_who') == "O'Brien = me"

def test_global_variable_never_set(folder):
	add(folder,'1.use.sql','/*\nUse Global Variables = gblvar_no\n*/\nSELECT 1')
	with pytest.raises(Exception,match='gblvar_no'):
		run.zetl().proper_run('etl1')

def test_changed_files_are_noticed(folder):
	add(folder,'1.old.sql','SELECT 1')
	add(folder,'2.gone.sql','SELECT 2')
	z = run.zetl()
	z.proper_run('etl1')
	z.execute("UPDATE z_etl SET steptablename = 'z_log'")
	(folder / 'zetl_scripts/etl1/1.old.sql').rename(folder / 'zetl_scripts/etl1/1.new.sql')
	(folder / 'zetl_scripts/etl1/2.gone.sql').unlink()
	z.proper_run('etl1')
	assert list(z.zetldb.db.query('SELECT stepnum,cmdfile,steptablename FROM z_etl')) == [(1.0,'1.new.sql','z_log')]
	assert log(z)[-1][2] == 3 # the size of the step's table

def test_two_files_with_one_number(folder):
	add(folder,'1.a.sql','SELECT 1')
	add(folder,'1.b.sql','SELECT 2')
	with pytest.raises(Exception,match='two files'):
		run.zetl().proper_run('etl1')

def test_similar_names_are_separate(folder):
	add(folder,'1.a.sql','SELECT 1','load_a')
	add(folder,'1.a.sql','SELECT 1','loadXa')
	z = run.zetl()
	z.zetldb.load_folders_to_zetl()
	z.zetldb.empty_zetl('load_a')
	assert z.zetldb.db.queryone('SELECT count(*) FROM z_etl') == 1

def test_failed_sql_stops_and_is_logged(folder):
	add(folder,'1.bad.sql','SELECT * FROM missing_table')
	add(folder,'2.next.sql','SELECT 1')
	z = run.zetl()
	with pytest.raises(SystemExit) as stopped:
		z.proper_run('etl1')
	assert stopped.value.code == 1
	assert len(log(z)) == 1 and 'missing_table' in log(z)[0][4]
	assert z.get_current_activity() == 'idle'

def test_unknown_name(folder):
	with pytest.raises(Exception,match='nope'):
		run.zetl().proper_run('nope')

def test_python_and_bat_steps(folder):
	add(folder,'1.p.py','import sys\nprint("python",sys.argv[1:])','my etl')
	if os.name == 'nt':
		add(folder,'2.b.bat','@echo off\necho bat %1','my etl')
	z = run.zetl(silent_on=True)
	z.proper_run('my etl','one two')
	outputs = [row[3] for row in log(z)]
	assert outputs[0] == "python ['one', 'two']"
	if os.name == 'nt':
		assert outputs[1] == 'bat one'

def test_failed_python_step(folder):
	add(folder,'1.p.py','import sys\nprint("before")\nsys.exit(3)')
	z = run.zetl(silent_on=True)
	with pytest.raises(SystemExit) as stopped:
		z.proper_run('etl1')
	assert stopped.value.code == 3
	assert log(z)[0][3] == 'before' and '3' in log(z)[0][4]

def test_other_parent_and_script_folders(folder):
	(folder / 'data').mkdir()
	add(folder,'1.a.sql','SELECT 1')
	z = run.zetl(str(folder / 'data'),str(folder / 'zetl_scripts'))
	z.proper_run('etl1')
	assert (folder / 'data' / 'local_sqlite_db').exists() and not (folder / 'local_sqlite_db').exists()

def test_steps_from_csv(folder):
	add(folder,'1.a.sql','SELECT 1')
	z = run.zetl()
	z.zetldb.load_folders_to_zetl()
	add(folder,'z_etl.csv','stepnum,cmdfile,steptablename,estrowcount\n1.0,1.a.sql,"b",None\n')
	z.zetldb.load_z_etlcsv_if_forced('etl1','-f')
	assert list(z.zetldb.db.query('SELECT etl_name,stepnum,cmdfile,steptablename,estrowcount FROM z_etl')) == [('etl1',1.0,'1.a.sql','b',None)]

def test_python_command_on_each_system():
	assert run.python_command('my etl/1.a.py','one "two three"',False) == [sys.executable,'my etl/1.a.py','one','two three']
	assert run.python_command('my etl\\1.a.py','one "two three"',True).endswith('"my etl\\1.a.py" one "two three"')

def test_etls_are_sorted(folder):
	for etl in ('b','c','a'):
		add(folder,'1.a.sql','SELECT 1',etl)
	assert menu.etl_menu().etl_list[1:] == ['a','b','c']

# ---- Postgres and MySQL steps, with a stand-in connection

class StandInCursor:
	description = None
	rowcount = 5

class StandIn:
	def __init__(self):
		self.calls = []
		self.cur = StandInCursor()
	def useConnectionDetails(self,*details): self.calls.append(('use',) + details)
	def connect(self): self.calls.append(('connect',))
	def dbstr(self): return 'stand-in'
	def execute(self,sql): self.calls.append(('execute',sql))
	def commit(self): pass
	def close(self): self.calls.append(('close',))
	def does_table_exist(self,name): return False

@pytest.mark.parametrize('db_type,opener,details',[
	('Postgres','postgres_db',('u','p','h','1','d','s')),
	('MySQL','mysql_db',('u','p','h','1','d')),
])
def test_named_connection(folder,monkeypatch,db_type,opener,details):
	db = StandIn()
	monkeypatch.setattr(run,opener,lambda: db)
	other = 'mysql_db' if opener == 'postgres_db' else 'postgres_db'
	monkeypatch.setattr(run,other,lambda: pytest.fail('opened the wrong database'))
	add(folder,'1.a.sql','/*\nDB_TYPE=' + db_type + '\nDB_USERNAME=u\nDB_USERPWD=p\nDB_HOST=h\nDB_PORT=1\nDB_NAME=d\nDB_SCHEMA=s\n*/\nDELETE FROM a; DELETE FROM b')
	z = run.zetl()
	z.proper_run('etl1')
	assert db.calls == [('use',) + details,('execute','DELETE FROM a'),('execute','DELETE FROM b'),('close',)]
	assert [row[2] for row in log(z)] == [5,5]

def test_unknown_db_type(folder):
	add(folder,'1.a.sql','/*\nDB_TYPE=Oracle\n*/\nSELECT 1')
	with pytest.raises(Exception,match='DB_TYPE'):
		run.zetl().proper_run('etl1')

@pytest.mark.skipif(not PGPORT,reason='needs a throwaway Postgres server')
def test_real_postgres(folder,monkeypatch):
	monkeypatch.setenv('PGPORT',PGPORT)
	settings = '/*\nDB_TYPE=Postgres\nDB_USERNAME=postgres\nDB_USERPWD=x\nDB_HOST=127.0.0.1\nDB_PORT=' + PGPORT + '\nDB_NAME=postgres\nDB_SCHEMA=zetl_test\n*/\n'
	add(folder,'1.a.sql',settings + """
		DROP SCHEMA IF EXISTS zetl_test CASCADE; CREATE SCHEMA zetl_test;
		CREATE TEMP TABLE keepme AS SELECT 7 as n;
		CREATE TABLE inschema (n int);
		CREATE FUNCTION addone() RETURNS int AS $$ BEGIN INSERT INTO zetl_test.inschema VALUES (1); RETURN 9; END; $$ LANGUAGE plpgsql;
		SELECT addone() as nine;
		INSERT INTO inschema SELECT n FROM keepme RETURNING n;""")
	add(folder,'2.b.sql',settings + 'SELECT count(*) as c FROM zetl_test.inschema;')
	z = run.zetl()
	z.proper_run('etl1')
	assert [row[3] for row in log(z)][-3:] == ['nine\n9\n','n\n7\n','c\n2\n']

@pytest.mark.parametrize('statement,change',[
	('BEGIN','begin'),('begin transaction','begin'),('START TRANSACTION READ WRITE','begin'),('COMMIT AND CHAIN','begin'),
	('COMMIT','end'),('END','end'),('ROLLBACK','end'),('ROLLBACK TO SAVEPOINT a',''),('SELECT 1',''),('',''),
])
def test_transaction_change(statement,change):
	assert transaction_change(statement) == change

class SavingStandIn(StandIn):
	def commit(self): self.calls.append(('commit',))
	def execute(self,sql):
		StandIn.execute(self,sql)
		if sql == 'bad':
			raise Exception('bad sql')

def test_transaction_is_saved_by_its_commit(folder,monkeypatch):
	db = SavingStandIn()
	monkeypatch.setattr(run,'mysql_db',lambda: db)
	add(folder,'1.a.sql','/*\nDB_TYPE=MySQL\n*/\na; BEGIN; b; c; COMMIT; d')
	run.zetl().proper_run('etl1')
	assert [call[-1] for call in db.calls][1:] == ['a','commit','BEGIN','b','c','COMMIT','commit','d','commit','close']

@pytest.mark.parametrize('sql,error',[('BEGIN; a; bad; COMMIT',SystemExit),('BEGIN; a',Exception)])
def test_unfinished_transaction_is_not_saved(folder,monkeypatch,sql,error):
	db = SavingStandIn()
	monkeypatch.setattr(run,'mysql_db',lambda: db)
	add(folder,'1.a.sql','/*\nDB_TYPE=MySQL\n*/\n' + sql)
	with pytest.raises(error):
		run.zetl().proper_run('etl1')
	assert ('commit',) not in db.calls
	assert db.calls[-1] == ('close',)

def test_sqlite_transaction_is_refused_before_anything_runs(folder):
	add(folder,'1.a.sql','CREATE TABLE early (n int); BEGIN; DELETE FROM early; COMMIT')
	z = run.zetl()
	with pytest.raises(Exception,match='Nothing in this file was run'):
		z.proper_run('etl1')
	assert not z.zetldb.db.does_table_exist('early')

# ---- command line

def test_command_line(folder):
	add(folder,'1.a.sql',"SELECT 'hello <ARGV1>' as h")
	result = command(folder,'zetl.run')
	assert result.returncode == 0 and 'etl1' in result.stdout
	result = command(folder,'zetl.run','ETL1','there')
	assert result.returncode == 0 and 'hello there' in result.stdout
	result = command(folder,'zetl.view','etl1')
	assert result.returncode == 0 and '1.a.sql' in result.stdout
	for args in (('zetl.run','nope'),('zetl.view','nope'),('zetl.zetl_this_folder','nope'),('zetl.zetl_this_file','nope.sql')):
		result = command(folder,*args)
		assert result.returncode == 1 and 'nope' in result.stdout and 'Traceback' not in result.stderr

def test_this_file_and_folder(folder):
	add(folder,'1.a.sql','SELECT 41+1 as n')
	(folder / 'plain name.sql').write_text('SELECT 43 as n')
	result = command(folder,'zetl.zetl_this_folder',os.path.join('zetl_scripts','etl1'))
	assert result.returncode == 0 and '42' in result.stdout
	result = command(folder,'zetl.zetl_this_file','plain name.sql')
	assert result.returncode == 0 and '\n43' in result.stdout

def test_menu(folder,monkeypatch,capsys):
	add(folder,'1.bad.sql','SELECT * FROM missing_table')
	keys = iter('z91' + '0')
	monkeypatch.setattr(menu.readchar,'readchar',lambda: next(keys))
	with pytest.raises(SystemExit):
		menu.main()
	out = capsys.readouterr().out
	assert out.count('Please pick') == 2 and 'etl1 failed' in out and 'zetl_scripts' not in out.split('failed')[-1]

def test_menu_without_etls(folder):
	with pytest.raises(SystemExit):
		menu.main()

# ---- import and export

@pytest.fixture
def saved_sqlite(folder):
	from sqlitedave_package.sqlitedave import sqlite_db
	db = sqlite_db('mine.db')
	db.saveConnectionDefaults('mine.db')
	return db

def test_truncate_is_read_from_its_own_parameter(folder,saved_sqlite):
	(folder / 'sub').mkdir()
	(folder / 'sub' / 'a.csv').write_text('id,name\n1,dave\n2,frank\n')
	counts = []
	for extra in ((),('False',),('True',),(),('maybe',)):
		result = command(folder,'zetl.sqlite_import',os.path.join('sub','a.csv'),'people',*extra)
		assert result.returncode == (1 if extra == ('maybe',) else 0), result.stdout + result.stderr
		counts.append(saved_sqlite.queryone('SELECT count(*) FROM people'))
	assert counts == [2,4,2,4,4]
	assert (folder / 'sub' / 'z.people.ddl').exists()

def test_import_without_a_table_name(folder,saved_sqlite):
	(folder / 'pets.csv').write_text('id,name\n1,rex\n')
	result = command(folder,'zetl.sqlite_import','pets.csv')
	assert result.returncode == 0
	made = result.stdout.strip().split('imported to ')[-1] # schemawizard makes up a name
	assert saved_sqlite.queryone('SELECT count(*) FROM ' + made) == 1
	assert (folder / 'z.pets.ddl').exists()

def test_import_of_a_missing_file(folder,saved_sqlite):
	result = command(folder,'zetl.sqlite_import','nope.csv')
	assert result.returncode == 1 and 'Traceback' not in result.stderr

def test_export_and_extract(folder,saved_sqlite):
	saved_sqlite.execute("CREATE TABLE t AS SELECT 1 as a, 'x' as b")
	assert command(folder,'zetl.sqlite_export','t').returncode == 0
	assert (folder / 't.tsv').read_text().split() == ['a','b','1','x']
	assert command(folder,'zetl.sqlite_extract','SELECT b FROM t','q.csv',',').returncode == 0
	assert (folder / 'q.csv').read_text().split() == ['b','x']
	assert command(folder,'zetl.sqlite_export','t','t2.tsv','\\t').returncode == 0
	assert (folder / 't2.tsv').read_text() == (folder / 't.tsv').read_text()
	assert command(folder,'zetl.sqlite_export','missing').returncode == 1

@pytest.mark.parametrize('program',[db + '_' + action for db in ('sqlite','postgres','mysql') for action in ('import','export','extract')])
def test_usage(folder,program):
	result = command(folder,'zetl.' + program)
	assert result.returncode == 0 and 'zetl.' + program in result.stdout

def test_words():
	assert csvtools.yes_or_no('TRUE') and not csvtools.yes_or_no('False')
