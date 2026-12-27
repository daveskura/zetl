"""
  Dave Skura

  Reads the .sql files in an ETL: their settings, and the statements to run.
"""
import re
import sqlite3

SETTINGS = ('SHOWQUERY','DB_TYPE','DB_USERNAME','DB_USERPWD','DB_HOST','DB_PORT','DB_NAME','DB_SCHEMA')

def is_command_comment(sql,i):
	"""True for /*! and /*+, which MySQL reads as commands and hints."""
	return sql[i+2:i+3] in ('!','+')

def tokens(sql,db_type=''):
	"""Split sql into (kind, text), where kind is comment, quoted, end (a semicolon) or code."""
	mysql = db_type.strip().upper() == 'MYSQL'
	postgres = db_type.strip().upper() == 'POSTGRES'
	i = 0
	while i < len(sql):
		ch = sql[i]
		start = i
		if sql.startswith('--',i) and (not mysql or sql[i+2:i+3].isspace() or i + 2 == len(sql)) or (mysql and ch == '#'):
			end = sql.find('\n',i)
			i = len(sql) if end == -1 else end
			yield 'comment', sql[start:i]

		elif sql.startswith('/*',i):
			kind = 'code' if is_command_comment(sql,i) else 'comment'
			depth = 1
			i += 2
			while i < len(sql) and depth > 0:
				if sql.startswith('*/',i):
					depth -= 1
					i += 2
				elif postgres and sql.startswith('/*',i): # only Postgres nests comments
					depth += 1
					i += 2
				else:
					i += 1
			yield kind, sql[start:i]

		elif ch in '\'"`':
			before = sql[max(0,i-2):i].upper()
			backslash = ch != '`' and (mysql or (postgres and ch == "'" and before[-1:] == 'E' and not before[:-1].isalnum()))
			i += 1
			while i < len(sql) and sql[i] != ch:
				i += 2 if backslash and sql[i] == '\\' else 1
			i = min(i + 1,len(sql))
			yield 'quoted', sql[start:i]

		elif postgres and ch == '$' and re.match(r'\$(?:[A-Za-z_]\w*)?\$',sql[i:]) and not sql[max(0,i-1):i].isalnum():
			tag = re.match(r'\$(?:[A-Za-z_]\w*)?\$',sql[i:]).group(0)
			end = sql.find(tag,i + len(tag))
			i = len(sql) if end == -1 else end + len(tag)
			yield 'quoted', sql[start:i]

		elif ch == ';':
			i += 1
			yield 'end', ch

		else:
			i += 1
			yield 'code', ch

def split_sql(sql,db_type=''):
	"""Return the statements in sql, without comments or the semicolons between them."""
	statements = []
	current = ''
	for kind, text in tokens(sql,db_type):
		if kind == 'comment':
			current += ' ' # so the words on each side stay apart
		elif kind == 'end':
			# a sqlite trigger holds semicolons of its own
			trigger = db_type.strip() == '' and re.match(r'\s*CREATE\s+(TEMP\s+|TEMPORARY\s+)?TRIGGER\b',current,re.IGNORECASE)
			if trigger and not sqlite3.complete_statement(current + ';'):
				current += ';'
			else:
				statements.append(current)
				current = ''
		else:
			current += text
	statements.append(current)

	return [statement.strip() for statement in statements if statement.strip() != '']

def transaction_change(statement):
	"""Return 'begin' or 'end' when the statement starts or finishes a transaction, otherwise ''."""
	words = statement.upper().split()
	first = words[0] if words else ''
	if first == 'BEGIN' or words[:2] == ['START','TRANSACTION']:
		return 'begin'
	if first in ('COMMIT','END','ROLLBACK','ABORT'):
		if first == 'ROLLBACK' and 'TO' in words: # back to a savepoint, so the transaction is still open
			return ''
		chained = words[-2:] == ['AND','CHAIN']
		return 'begin' if chained else 'end'
	return ''

def read_settings(sql):
	"""Return (settings, global variables to save, names of global variables to use) from the comments in sql."""
	settings = {name: '' for name in SETTINGS}
	settings['SHOWQUERY'] = 'True'
	new_globals = {}
	used_globals = []

	for kind, text in tokens(sql):
		if kind != 'comment' or text.startswith('--'):
			continue
		for line in text.replace('/*','').replace('*/','').splitlines():
			name, equals, value = line.partition('=')
			name = name.strip()
			value = value.strip()
			if equals == '':
				continue
			if name in settings or re.fullmatch(r'ARGV\d+',name):
				settings[name] = value
			elif name.upper().startswith('GBLVAR_'):
				new_globals[name] = value
			elif name.upper() == 'USE GLOBAL VARIABLES':
				used_globals += [used.strip() for used in value.split(',') if used.strip() != '']

	return settings, new_globals, used_globals
