"""
  Dave Skura, Mar,2023

  Runs one .sql, .py or .bat file.
"""
import sys

from zetl.run import zetl

def main():
	if len(sys.argv) == 1: # no parameters
		print('')
		print('usage: ')
		print('python -m zetl.zetl_this_file [file] [parameter]')
		print('-----------')

	else:
		try:
			zetl().proper_file_run(sys.argv[1],' '.join(sys.argv[2:]))
		except Exception as e:
			print(str(e))
			sys.exit(1)

if __name__ == '__main__':
	main()
