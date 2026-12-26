"""
  Dave Skura

  Global variables, which one ETL step can save for later steps to use.
"""
from sqlitedave_package.sqlitedave import sqlite_db

class var:
	def __init__(self,db=None):
		self.db = db or sqlite_db('local_sqlite_db')

	def set_global_variable(self,variable_name,variable_value):
		self.create_var_table()
		self.db.execute('INSERT OR REPLACE INTO z_global(name,value) VALUES (?,?)',(variable_name,variable_value))

	def get_global_variable(self,variable_name):
		"""Return the saved value, or None if it was never set."""
		self.create_var_table()
		return self.db.queryone('SELECT value FROM z_global WHERE name = ?',(variable_name,))

	def create_var_table(self):
		self.db.execute('CREATE TABLE IF NOT EXISTS z_global (name text PRIMARY KEY, value text)')
