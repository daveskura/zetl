/*
  With no DB_TYPE, sql runs on zetl's own sqlite database, local_sqlite_db.
  <ARGV1> is the parameter given on the command line.  This is used when there isn't one:
ARGV1 = nothing
*/

DROP TABLE IF EXISTS demo1_people;
CREATE TABLE demo1_people (name text, age integer);
INSERT INTO demo1_people VALUES ('dave',50),('frank',75);

SELECT name, age, 'You passed <ARGV1>' as parameter
FROM demo1_people;
