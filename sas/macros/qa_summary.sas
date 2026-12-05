/*---------------------------------------------------------------------------
  Program: qa_summary.sas
  Purpose: %qa_summary: print QA.RESULTS and a count of checks per status.
  Notes:   Failures are not written to the log as ERRORs: the orchestrator reads QA.RESULTS and exits
           with code 2, which keeps QA failures apart from log gate failures (code 3).
---------------------------------------------------------------------------*/
%macro qa_summary;
proc print data=qa.results noobs;
    var table check status detail;
run;

proc sql;
    select status, count(*) as checks from qa.results group by status;
quit;
%mend qa_summary;
