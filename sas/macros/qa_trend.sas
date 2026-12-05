/*---------------------------------------------------------------------------
  Program: qa_trend.sas
  Purpose: %qa_trend(ds=, by=YEAR, max_change_pct=10): fail when the row count jumps between years.
  Notes:   Compares each year with the one before. Not used on claims: inpatient claims fall 46 pct
           from 2009 to 2010 because of how the synthetic data was built.
---------------------------------------------------------------------------*/
%macro qa_trend(ds=, by=YEAR, max_change_pct=10);
    %local worst;
    proc sql;
        create table work.qa_counts as
        select &by, count(*) as n from &ds group by &by order by &by;
    quit;
    data _null_;
        set work.qa_counts end=last;
        retain worst 0;
        previous = lag(n);
        if _n_ > 1 then worst = max(worst, abs(n - previous) / previous * 100);
        if last then call symputx('worst', round(worst, 0.01));
    run;
    %qa_log(&ds, TREND_&by, %sysevalf(&worst <= &max_change_pct),
            largest change &worst pct; up to &max_change_pct pct allowed)
%mend qa_trend;
