/*---------------------------------------------------------------------------
  Program: qa_init.sas
  Purpose: %qa_init: create an empty QA.RESULTS table.
  Notes:   Columns table, check, status, detail, run_id (plan section 5.4). Replaces the previous results.
---------------------------------------------------------------------------*/
%macro qa_init;
    proc sql;
        create table qa.results
            (table   char(32),
             check   char(40),
             status  char(4),
             detail  char(100),
             run_id  char(32));
    quit;
%mend qa_init;
