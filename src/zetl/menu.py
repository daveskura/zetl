"""
  Dave Skura

  Lists the ETLs and runs the one you pick.
"""
import sys

import readchar

from zetl.run import zetl

def main():
	em = etl_menu()
	while True:
		print('')
		option_count = em.show_menu()
		print('')
		if option_count == 1:
			print('There are no ETLs to run')
			sys.exit(0)

		if option_count <= 10:
			print('SINGLE CHAR ENTRY.  Select from 0 to ' + str(option_count-1))
			answer = readchar.readchar()
		else:
			answer = input('Select from 0 to ' + str(option_count-1) + ' :') or '0'

		if not (answer.isascii() and answer.isdigit()) or int(answer) >= option_count:
			print('Please pick a number from the list')
			continue

		user_selection = int(answer)
		if user_selection == 0:
			sys.exit(0)

		print('Running ',user_selection,em.etl_list[user_selection])
		em.run_zetl(em.etl_list[user_selection])

class etl_menu:
	def __init__(self):
		self.etl_list = []
		self.etlcount = 0
		self.findetls()

	def run_zetl(self,etl_name_to_run,run_parameter=''):
		"""Run an ETL, and come back to the menu even if it fails."""
		try:
			zetl().proper_run(etl_name_to_run,run_parameter)
		except SystemExit as e:
			if e.code:
				print(etl_name_to_run + ' failed')
		except Exception as e:
			print(str(e))
			print(etl_name_to_run + ' failed')

	def findetls(self):
		self.etl_list = ['exit from zetl.menu'] + zetl().zetldb.etl_folders()
		self.etlcount = len(self.etl_list)

	def show_menu(self):
		print('zetl menu\n --------------')
		for nbr in range(0,self.etlcount):
			print(nbr,'\t' + self.etl_list[nbr])

		return self.etlcount

if __name__ == '__main__':
	main()
