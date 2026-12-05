/*---------------------------------------------------------------------------
  Program: qa_log.sas
  Purpose: %qa_log(ds, check, pass, detail): add one row to QA.RESULTS.
  Notes:   pass is 1 or 0 and becomes PASS or FAIL. Needs &run_id. The detail text must not contain commas.
---------------------------------------------------------------------------*/
%macro qa_log(ds, check, pass, detail);
    proc sql;
        insert into qa.results
        values ("%upcase(&ds)", "%upcase(&check)", "%sysfunc(ifc(&pass, PASS, FAIL))",
                "&detail", "&run_id");
    quit;
%mend qa_log;
