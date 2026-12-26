/*
SHOWQUERY = False
*/

SELECT id, etl_name, stepnum, part, cmdfile, rowcount, starttime, endtime, script_error
FROM z_log
ORDER BY id DESC
LIMIT 10;
