/*---------------------------------------------------------------------------
  Program: qa_check.sas
  Purpose: %qa_check(ds=, key=, min_rows=1, not_null=): row count, unique key and not-null checks.
  Notes:   key and not_null are space-separated column lists. Calls %qa_not_null with no missing allowed.
---------------------------------------------------------------------------*/
%macro qa_check(ds=, key=, min_rows=1, not_null=);
    %local n ndist keylist;
    %let keylist = %sysfunc(translate(&key, %str(,), %str( )));
    proc sql noprint;
        select count(*), count(distinct catx('|', &keylist))
        into :n trimmed, :ndist trimmed
        from &ds;
    quit;
    %qa_log(&ds, ROW_COUNT, %eval(&n >= &min_rows), &n rows; at least &min_rows expected)
    %qa_log(&ds, UNIQUE_KEY, %eval(&n = &ndist), %eval(&n - &ndist) duplicate keys)
    %if %length(&not_null) %then %do;
        %qa_not_null(ds=&ds, vars=&not_null)
    %end;
%mend qa_check;
