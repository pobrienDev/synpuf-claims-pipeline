/*---------------------------------------------------------------------------
  Program: qa_range.sas
  Purpose: %qa_range(ds=, var=, min=, max=, max_bad_pct=0): fail when too many values fall outside a range.
  Notes:   min or max may be left out. Missing values are not counted as outside.
---------------------------------------------------------------------------*/
%macro qa_range(ds=, var=, min=, max=, max_bad_pct=0);
    %local n bad;
    proc sql noprint;
        select count(*),
               sum(not missing(&var) and (0
                   %if %length(&min) %then or &var < &min;
                   %if %length(&max) %then or &var > &max;
               ))
        into :n trimmed, :bad trimmed
        from &ds;
    quit;
    %qa_log(&ds, RANGE_&var, %sysevalf(&bad * 100 <= &max_bad_pct * &n),
            &bad outside [&min to &max]; up to &max_bad_pct pct allowed)
%mend qa_range;
