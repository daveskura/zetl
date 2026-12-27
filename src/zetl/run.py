"""
  Dave Skura, Dec,2022

  Runs an ETL: the numbered .sql, .py and .bat files in a folder under zetl_scripts.
"""
import csv
import os
import shlex
import subprocess
import sys

from sqlitedave_package.sqlitedave import sqlite_db
from postgresdave_package.postgresdave import postgres_db
from mysqldave_package.mysqldave import mysql_db
from zetl.common import var
from zetl.sqltext import read_settings, split_sql, transaction_change

SCRIPT_TYPES = ('.sql','.ddl','.py','.bat')
MAX_LOGGED_OUTPUT = 8100

def main():
	my_zetl = zetl()

	if len(sys.argv) == 1: # no parameters
		my_zetl.loggerman('')
		my_zetl.loggerman('usage: ')
		my_zetl.loggerman('python -m zetl.run [etl_name] [parameter]')
		my_zetl.loggerman('python -m zetl.view [etl_name]')
		my_zetl.loggerman('python -m zetl.menu')
		my_zetl.loggerman('python -m zetl.zetl_this_file [file]')
		my_zetl.loggerman('python -m zetl.zetl_this_folder [folder]')
		my_zetl.loggerman('')
		for dbname in ('sqlite','postgres','mysql'):
			my_zetl.loggerman('python -m zetl.' + dbname + '_import [csv_filename] [tablename] [WithTruncate]')
			my_zetl.loggerman('python -m zetl.' + dbname + '_export [tablename] [csvfilename] [delimiter]')
			my_zetl.loggerman('python -m zetl.' + dbname + '_extract [query] [csvfilename] [delimiter]')
			my_zetl.loggerman('')
		my_zetl.loggerman('-----------')
		my_zetl.zetldb.load_folders_to_zetl()
		my_zetl.show_etl_name_list()

	else: # run the etl
		try:
			my_zetl.proper_run(sys.argv[1],' '.join(sys.argv[2:])) # ARGV1 in the .sql files
		except Exception as e:
			my_zetl.loggerman(str(e))
			sys.exit(1)

	sys.exit(0)

def script_step(filename):
	"""Return the step number of a file named number.activity.extension, or None for any other file."""
	parts = filename.split('.')
	if len(parts) != 3 or not filename.lower().endswith(SCRIPT_TYPES):
		return None
	try:
		return int(parts[0])
	except ValueError:
		return None

def python_command(filename,run_parameter='',windows=os.name == 'nt'):
	"""Return the command that runs a script with the Python that is running zetl."""
	command = [sys.executable,filename]
	if windows: # Windows programs split up their own parameters
		return subprocess.list2cmdline(command) + ' ' + run_parameter
	return command + shlex.split(run_parameter)

def rows_to_str(column_names,rows):
	lines = [','.join(column_names)]
	for row in rows:
		lines.append(','.join([str(val) for val in row]))
	return '\n'.join(lines) + '\n'

class zetl:
	def __init__(self,parent_dir='',script_dir='',silent_on=False):
		launch_dir = os.path.join(parent_dir or '.','')

		self.script_directory = script_dir or os.path.join('.','zetl_scripts')
		self.silent_on = silent_on
		self.tempfilename = launch_dir + 'zetl_pythonscript_temp.log'
		self.singlefile_zetlname = 'zetl.zetl_this_file'

		self.force = True
		self.zetldb = zetldbaccess(launch_dir,self.script_directory,self.silent_on)

	def set_logging_on(self):
		"""Write to a log file instead of the screen."""
		print(self.tempfilename)
		self.silent_on = True
		self.zetldb.silent_on = self.silent_on
		with open(self.tempfilename,'w',encoding='utf-8') as f:
			f.write('Begin Logging\n')

	def loggerman(self,logline):
		self.zetldb.loggerman(logline)

	def forcerun(self,etl_name_to_run,run_parameter=''):
		self.force = True
		self.proper_run(etl_name_to_run,run_parameter)

	def force_folder_run(self,folder):
		self.force = True
		self.proper_folder_run(folder)

	def run_as_activity(self,name,run_it):
		"""Call run_it unless another ETL is running, and record what is running."""
		activity = self.get_current_activity()
		if activity != 'idle' and not self.force:
			self.loggerman("zetl is currently busy with '" + activity + "'.  You can wait for it to finish, or set force to True.")
			return

		self.execute('DELETE FROM z_activity')
		self.execute('INSERT INTO z_activity(currently,previously) VALUES (?,?)',('Running ' + name,activity))
		try:
			run_it()
		finally: # a step that fails must not leave zetl looking busy
			self.execute("UPDATE z_activity SET currently = 'idle', previously = ?",('Running ' + name,))

	def proper_file_run(self,filename,run_parameter=''):
		"""Run one .sql, .ddl, .py or .bat file."""
		if not filename.lower().endswith(SCRIPT_TYPES):
			raise ValueError(filename + ' must end in ' + ', '.join(SCRIPT_TYPES))
		if not os.path.isfile(filename):
			raise FileNotFoundError('cannot open cmd file ' + filename)

		self.zetldb.empty_zetl(self.singlefile_zetlname)
		self.zetldb.load_thisfile_to_zetl(self.singlefile_zetlname,filename)
		self.run_as_activity(filename,lambda: self.run_file_etl(filename,run_parameter))

	def proper_folder_run(self,folder,run_parameter=''):
		"""Run the numbered files in any folder."""
		self.loggerman('Running ' + folder)
		self.zetldb.load_thisfolder_to_zetl(folder)
		self.zetldb.export_thisfolder_zetl(folder)
		self.run_as_activity(folder,lambda: self.runfolderetl(folder,run_parameter))

	def proper_run(self,etl_name_to_run,run_parameter=''):
		"""Run the numbered files in a folder under zetl_scripts."""
		etl_name = self.zetldb.find_etl(etl_name_to_run)
		self.loggerman('Running ' + etl_name)
		self.zetldb.load_folders_to_zetl(etl_name)
		self.zetldb.export_zetl(etl_name)
		self.run_as_activity(etl_name,lambda: self.runetl(etl_name,run_parameter))

	def logstepstart(self,etl_name,stepnum,cmdfile,steptablename,query,ipart):
		self.zetldb.create_table('z_log')
		self.execute("""
			INSERT INTO z_log (etl_name,dbuser,stepnum,cmdfile,steptablename,cmd_to_run,part,rundtm,starttime)
			VALUES (?,'zetl.run',?,?,?,?,?,current_timestamp,current_timestamp)
			""",(etl_name,stepnum,str(cmdfile),str(steptablename),query,ipart))
		return self.queryone('SELECT max(id) FROM z_log')

	def logstepend(self,lid,the_rowcount,consoleoutput='not-passed-in',database='not-passed-in'):
		if consoleoutput != 'not-passed-in':
			self.execute('UPDATE z_log SET script_output = ? WHERE id = ?',(consoleoutput,lid))
		if database != 'not-passed-in':
			self.execute('UPDATE z_log SET database = ? WHERE id = ?',(database,lid))

		self.execute('UPDATE z_log SET rowcount = ?, endtime = current_timestamp WHERE id = ?',(the_rowcount,lid))

	def RemoveComments(self,asql,db_type=''):
		return ';\n'.join(split_sql(asql,db_type))

	def log_script_error(self,lid=-1,pscript_error='',database='',pscript_output=''):
		try:
			self.execute('UPDATE z_log SET database = ?, script_output = ?, script_error = ?, endtime = current_timestamp WHERE id = ?',
				(database,pscript_output[-MAX_LOGGED_OUTPUT:],pscript_error[:MAX_LOGGED_OUTPUT],lid))
		except Exception as e: # the step's own error matters more than this one
			self.loggerman(str(e))

	def fill_in(self,sql,settings,global_variables):
		"""Replace SCRIPT{name} and <ARGV1> with their values."""
		for name, value in list(settings.items()) + list(global_variables.items()):
			sql = sql.replace('SCRIPT{' + name + '}',value)
			if name.startswith('ARGV'):
				sql = sql.replace('<' + name + '>',value)
		return sql

	def run_one_etl_step(self,etl_name,stepnum,steptablename,cmdfile,run_parameter='',cmdfilename=''):
		"""Run each statement in a .sql or .ddl file."""
		filename = cmdfilename or os.path.join(self.script_directory,etl_name,cmdfile)
		try:
			with open(filename,'r',encoding=script_encoding(filename)) as f:
				sqlfromfile = f.read()
		except OSError as e:
			raise Exception('cannot open cmd file ' + cmdfile + ': ' + str(e)) from e

		settings, global_variables, used_globals = read_settings(sqlfromfile)
		if run_parameter != '':
			settings['ARGV1'] = run_parameter
		settings.setdefault('ARGV1','')

		variables = var(self.zetldb.db)
		for name, value in global_variables.items():
			variables.set_global_variable(name,value)
		for name in used_globals:
			if name not in global_variables:
				value = variables.get_global_variable(name)
				if value is None:
					raise Exception(cmdfile + ' uses the global variable ' + name + ', which no step has set')
				global_variables[name] = value

		db_type = settings['DB_TYPE'].upper()
		if db_type not in ('','POSTGRES','MYSQL'):
			raise Exception(cmdfile + ': DB_TYPE must be either Postgres or MySQL')

		queries = split_sql(sqlfromfile,db_type)
		if db_type == '' and any(transaction_change(query) == 'begin' for query in queries):
			raise Exception(cmdfile + ': transactions need a DB_TYPE of Postgres or MySQL.  On sqlite, each statement is saved as it runs.  Nothing in this file was run.')

		dbconn = None
		ipart = 0
		in_transaction = False
		try:
			for individual_query in queries:
				ipart += 1
				self.loggerman('\n file ' + cmdfile + ', step ' + str(ipart))
				if settings['SHOWQUERY'].upper() == 'TRUE':
					self.loggerman(individual_query)

				individual_query = self.fill_in(individual_query,settings,global_variables)
				lid = self.logstepstart(etl_name,stepnum,cmdfile,steptablename,individual_query,ipart)
				database = settings['DB_TYPE']
				script_output = ''
				try:
					if db_type == '': # use the default connection
						database = 'default: ' + self.zetldb.db.dbstr()
						script_output, rowcount = self.run_default_query(individual_query)
					else:
						if dbconn is None: # one connection for the whole file, so temporary tables last
							dbconn = self.open_connection(settings)
						database = settings['DB_TYPE'] + ': ' + dbconn.dbstr()
						change = transaction_change(individual_query)
						if change != '':
							in_transaction = change == 'begin'
						script_output, rowcount = self.run_db_query(dbconn,individual_query,save=not in_transaction)

					self.logend_steptable(dbconn or self.zetldb.db,lid,steptablename,script_output,database,rowcount)
				except Exception as e:
					self.log_script_error(lid,str(e),database,script_output)
					self.loggerman(str(e))
					sys.exit(1) # closing the connection undoes an unfinished transaction

			if in_transaction:
				raise Exception(cmdfile + ' starts a transaction but never commits it, so its changes were undone.  Add COMMIT; at the end.')
		finally:
			if dbconn is not None:
				dbconn.close()

	def open_connection(self,settings):
		if settings['DB_TYPE'].upper() == 'POSTGRES':
			dbconn = postgres_db()
			self.connect_postgres(dbconn,settings)
		else:
			dbconn = mysql_db()
			self.connect_mysql(dbconn,settings)
		return dbconn

	def connect_postgres(self,postgresdb,script_variables):
		if script_variables['DB_HOST'] != '': # variables set in file.  use them to connect
			postgresdb.useConnectionDetails(script_variables['DB_USERNAME']
							,script_variables['DB_USERPWD']
							,script_variables['DB_HOST']
							,script_variables['DB_PORT'] or '5432'
							,script_variables['DB_NAME']
							,script_variables['DB_SCHEMA'] or 'public'
							)
		else: # use default postgres connection
			postgresdb.connect()
		self.loggerman(postgresdb.dbstr())

	def connect_mysql(self,mysqldb,script_variables):
		if script_variables['DB_HOST'] != '': # variables set in file.  use them to connect
			mysqldb.useConnectionDetails(script_variables['DB_USERNAME']
							,script_variables['DB_USERPWD']
							,script_variables['DB_HOST']
							,script_variables['DB_PORT'] or '3306'
							,script_variables['DB_NAME']
							)
		else: # use default mysql connection
			mysqldb.connect()
		self.loggerman(mysqldb.dbstr())

	def run_default_query(self,individual_query):
		"""Run a statement on zetl's own sqlite database.  Returns (output, number of rows returned)."""
		data = self.zetldb.db.query(individual_query)
		if not data.column_names:
			return '', 0

		script_output = rows_to_str(data.column_names,data)
		self.loggerman('\n' + script_output)
		return script_output, data.rowcount

	def run_db_query(self,dbconn,individual_query,save=True):
		"""Run a statement on Postgres or MySQL.  Returns (output, number of rows returned or changed).

		save is False inside a transaction, which the script saves with its own COMMIT.
		"""
		script_output = ''
		dbconn.execute(individual_query)
		rowcount = dbconn.cur.rowcount
		if dbconn.cur.description: # it returned rows
			rows = dbconn.cur.fetchall()
			rowcount = len(rows)
			script_output = rows_to_str([col[0] for col in dbconn.cur.description],rows)
			self.loggerman('\n' + script_output)
		if save:
			dbconn.commit()

		return script_output, max(rowcount,0)

	def logend_steptable(self,dbconn,lid,steptablename='',script_output='',database='',rowcount=0):
		"""Log the step, with the size of its table if it names one."""
		if steptablename != '' and dbconn.does_table_exist(steptablename):
			rowcount = dbconn.queryone('SELECT COUNT(*) FROM ' + steptablename)

		self.logstepend(lid,rowcount,script_output,database)

	def get_current_activity(self):
		"""Return what is running, or idle."""
		self.zetldb.create_table('z_activity')
		return self.queryone('SELECT currently FROM z_activity') or 'idle'

	def run_command_step(self,etl_name,stepnum,cmdfile,steptablename,filename,run_parameter=''):
		"""Run a .py or .bat file, and stop if it fails."""
		if cmdfile.lower().endswith('.py'):
			description = 'Python script'
			command = python_command(filename,run_parameter)
			shell = False
		else:
			if os.name != 'nt':
				raise Exception(cmdfile + ': .bat files only run on Windows')
			description = 'Windows bat script'
			command = '"' + os.path.normpath(filename) + '" ' + run_parameter
			shell = True

		lid = self.logstepstart(etl_name,stepnum,cmdfile,steptablename,description,0)
		self.loggerman('\n file ' + cmdfile + '\n')

		consoleoutput = ''
		if self.silent_on:
			result = subprocess.run(command,shell=shell,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
			consoleoutput = result.stdout.decode('utf-8',errors='replace').replace('\r\n','\n').strip()
			self.loggerman(consoleoutput)
		else:
			sys.stdout.flush() # so the script's output appears in order
			result = subprocess.run(command,shell=shell)

		database = self.zetldb.db.dbstr()
		if result.returncode != 0:
			message = filename + ' failed with error_code ' + str(result.returncode)
			self.loggerman(message)
			self.log_script_error(lid,message,database,consoleoutput)
			self.logstepend(lid,0)
			sys.exit(result.returncode)

		self.logstepend(lid,0,consoleoutput[-MAX_LOGGED_OUTPUT:],database)

	def run_step(self,etl_name,stepnum,cmdfile,steptablename,filename,run_parameter=''):
		if cmdfile.lower().endswith(('.sql','.ddl')):
			self.run_one_etl_step(etl_name,stepnum,steptablename,cmdfile,run_parameter,filename)
		else:
			self.run_command_step(etl_name,stepnum,cmdfile,steptablename,filename,run_parameter)

	def run_steps(self,etl_name,folder,run_parameter=''):
		steps = list(self.zetldb.db.query('SELECT stepnum,steptablename,cmdfile FROM z_etl WHERE etl_name = ? ORDER BY stepnum',(etl_name,)))
		if len(steps) == 0:
			self.loggerman('There are no files named number.activity.extension in ' + folder)

		for stepnum, steptablename, cmdfile in steps:
			self.run_step(etl_name,stepnum,cmdfile,steptablename or '',os.path.join(folder,cmdfile),run_parameter)

	def runfolderetl(self,folder,run_parameter=''):
		self.run_steps(folder,folder,run_parameter)

	def run_file_etl(self,cmdfile,run_parameter=''):
		self.run_step(self.singlefile_zetlname,1,cmdfile,'',cmdfile,run_parameter)

	def runetl(self,etl_name,run_parameter=''):
		self.run_steps(etl_name,os.path.join(self.script_directory,etl_name),run_parameter)

	def show_etl_name_list(self):
		for etl_name in self.zetldb.etl_folders():
			self.loggerman(' ' + etl_name)

	def execute(self,prm,params=()):
		return self.zetldb.db.execute(prm,params)

	def commit(self):
		return self.zetldb.db.commit()

	def queryone(self,prm,params=()):
		return self.zetldb.db.queryone(prm,params)

def script_encoding(filename):
	"""Return utf-8 when the file is valid utf-8, otherwise the encoding Windows uses here."""
	try:
		with open(filename,'r',encoding='utf-8-sig') as f:
			f.read()
		return 'utf-8-sig'
	except UnicodeDecodeError:
		return None

class zetldbaccess:
	"""The sqlite database that holds the list of steps and the log."""

	def __init__(self,parent_dir='',script_dir='',silent_on=False):
		launch_dir = os.path.join(parent_dir or '.','')

		self.db = sqlite_db(launch_dir + 'local_sqlite_db')
		self.db.connect()

		self.script_directory = script_dir or os.path.join('.','zetl_scripts')
		self.tempfilename = launch_dir + 'zetl_pythonscript_temp.log'
		self.silent_on = silent_on
		self.create_table('z_etl')

	def loggerman(self,logline):
		if self.silent_on:
			with open(self.tempfilename,'a',encoding='utf-8') as f:
				f.write(logline + '\n')
		else:
			print(logline)

	def etl_folders(self):
		"""Return the names of the folders in zetl_scripts."""
		if not os.path.isdir(self.script_directory):
			self.loggerman('There is no folder ' + self.script_directory + ' here')
			return []
		return sorted([f.name for f in os.scandir(self.script_directory) if f.is_dir() and f.name != '__pycache__'])

	def find_etl(self,etl_name):
		"""Return the name of the ETL's folder as it is on disk."""
		folders = self.etl_folders()
		if etl_name in folders:
			return etl_name
		for folder in folders:
			if folder.lower() == etl_name.lower():
				return folder
		raise Exception(etl_name + ' does not exist in ' + self.script_directory)

	def export_steps(self,etl_name,folder):
		qry = 'SELECT stepnum,cmdfile,steptablename,estrowcount FROM z_etl WHERE etl_name = ? ORDER BY stepnum'
		data = self.db.query(qry,(etl_name,))
		with open(os.path.join(folder,'z_etl.csv'),'w',newline='',encoding='utf-8') as f:
			writer = csv.writer(f)
			writer.writerow(data.column_names)
			for row in data:
				writer.writerow(['None' if val is None else val for val in row])

	def export_thisfolder_zetl(self,folder):
		self.export_steps(folder,folder)

	def export_zetl(self,etl_name=''):
		"""Write z_etl.csv, the list of steps, in the ETL's folder, or in all of them."""
		for name in ([etl_name] if etl_name != '' else self.etl_folders()):
			self.export_steps(name,os.path.join(self.script_directory,name))

	def empty_zetl(self,etl_name=''):
		self.create_table('z_etl')
		if etl_name != '':
			self.db.execute('DELETE FROM z_etl WHERE upper(etl_name) = upper(?)',(etl_name,))
		else:
			self.db.execute('DELETE FROM z_etl')

	def create_table(self,tbl):
		"""Create one of zetl's own tables if it isn't there."""
		columns = {
			'z_etl': """
				etl_name text,
				stepnum real,
				steptablename text,
				estrowcount integer,
				cmdfile text,
				cmd_to_run text,
				note text,
				dtm text
			""",
			'z_activity': """
				activity_type real PRIMARY KEY,
				currently text,
				previously text,
				keyfld text,
				prvkeyfld text,
				dtm text
			""",
			'z_log': """
				id INTEGER PRIMARY KEY AUTOINCREMENT,
				dbuser text,
				rundtm text,
				etl_name text,
				stepnum real,
				part INTEGER,
				steptablename text,
				rowcount integer,
				starttime text,
				endtime text,
				cmd_to_run text,
				script_output text,
				script_error text,
				cmdfile text,
				database text,
				dtm text
			"""
		}
		self.db.execute('CREATE TABLE IF NOT EXISTS ' + tbl.lower() + ' (' + columns[tbl.lower()] + ')')

	def load_z_etlcsv_if_forced(self,etl_name='',option=''):
		"""With the option -f, replace the ETL's steps with those in its z_etl.csv."""
		if etl_name == '' or option != '-f':
			return

		self.empty_zetl(etl_name)
		csv_filename = os.path.join(self.script_directory,etl_name,'z_etl.csv')
		with open(csv_filename,'r',newline='',encoding='utf-8') as f:
			for row in csv.DictReader(f):
				values = [None if (row.get(col) or 'none').lower() in ('none','null') else row[col] for col in ('stepnum','cmdfile','steptablename','estrowcount')]
				self.db.execute('INSERT INTO z_etl(etl_name,stepnum,cmdfile,steptablename,estrowcount) VALUES (?,?,?,?,?)',[etl_name] + values)

	def is_an_int(self,prm):
		try:
			int(prm)
			return True
		except (TypeError, ValueError):
			return False

	def add_etl_step(self,p_etl_name,p_etl_step,p_etl_filename):
		self.db.execute('INSERT INTO z_etl(etl_name,stepnum,cmdfile) VALUES (?,?,?)',(p_etl_name,int(p_etl_step),p_etl_filename))

	def etl_step_exists(self,etl_name,etl_step):
		return self.db.queryone('SELECT COUNT(*) FROM z_etl WHERE etl_name = ? and stepnum = ?',(etl_name,int(etl_step))) > 0

	def load_steps(self,etl_name,folder):
		"""Make the list of steps match the files in the folder, keeping the details of steps already listed."""
		files = {}
		for filename in sorted(os.listdir(folder)):
			step = script_step(filename)
			if step is None:
				continue
			if step in files:
				raise Exception('Step ' + str(step) + ' of ' + etl_name + ' has two files, ' + files[step] + ' and ' + filename + '.  Give each its own number.')
			files[step] = filename

		for stepnum, cmdfile in self.db.query('SELECT stepnum,cmdfile FROM z_etl WHERE etl_name = ?',(etl_name,)):
			if stepnum not in files:
				self.db.execute('DELETE FROM z_etl WHERE etl_name = ? and stepnum = ?',(etl_name,stepnum))
			elif files[stepnum] != cmdfile:
				self.db.execute('UPDATE z_etl SET cmdfile = ? WHERE etl_name = ? and stepnum = ?',(files[stepnum],etl_name,stepnum))

		for step, filename in files.items():
			if not self.etl_step_exists(etl_name,step):
				self.add_etl_step(etl_name,step,filename)

	def load_thisfile_to_zetl(self,etl_name,etl_script_file):
		"""List one file as step 1."""
		if etl_script_file.lower().endswith(SCRIPT_TYPES) and not self.etl_step_exists(etl_name,1):
			self.add_etl_step(etl_name,1,etl_script_file)

	def load_thisfolder_to_zetl(self,folder):
		self.load_steps(folder,folder)

	def load_folders_to_zetl(self,this_etl_name='all'):
		for etl_name in self.etl_folders():
			if this_etl_name in ('all',etl_name):
				self.load_steps(etl_name,os.path.join(self.script_directory,etl_name))

if __name__ == '__main__':
	main()
