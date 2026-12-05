/*---------------------------------------------------------------------------
  Program: qa_not_null.sas
  Purpose: %qa_not_null(ds=, vars=, max_null_pct=0): fail when a listed column is missing too often.
  Notes:   One NOT_NULL_<column> row per column. max_null_pct is the share of rows allowed to be missing.
---------------------------------------------------------------------------*/
%macro qa_not_null(ds=, vars=, max_null_pct=0);
    %local n i var nmiss;
    %do i = 1 %to %sysfunc(countw(&vars, %str( )));
        %let var = %scan(&vars, &i, %str( ));
        proc sql noprint;
            select count(*), sum(missing(&var)) into :n trimmed, :nmiss trimmed from &ds;
        quit;
        %qa_log(&ds, NOT_NULL_&var, %sysevalf(&nmiss * 100 <= &max_null_pct * &n),
                &nmiss missing; up to &max_null_pct pct allowed)
    %end;
%mend qa_not_null;
