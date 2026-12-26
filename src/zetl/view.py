"""
  Dave Skura, Dec,2022

  Shows the steps in an ETL without running them.
"""
import os
import sys

from zetl.run import zetl

def main():
	my_zetl = zetl()
	if len(sys.argv) == 1: # no parameters
		print('')
		print('usage: ')
		print('python -m zetl.view [etl_name] ')
		print('-----------')
		my_zetl.show_etl_name_list()

	else:
		try:
			showetl(sys.argv[1],my_zetl)
		except Exception as e:
			print(str(e))
			sys.exit(1)

def showetl(etl_name_to_run,my_zetl=None):
	my_zetl = my_zetl or zetl()
	etl_name = my_zetl.zetldb.find_etl(etl_name_to_run)
	my_zetl.zetldb.load_folders_to_zetl(etl_name)
	my_zetl.zetldb.export_zetl(etl_name)

	folder = os.path.join(my_zetl.script_directory,etl_name)
	print('')
	print('zetl: ' + etl_name)
	print('folder: ' + folder)
	print('-----------')
	with open(os.path.join(folder,'z_etl.csv'),'r',encoding='utf-8') as f:
		print(f.read())

if __name__ == '__main__':
	main()
