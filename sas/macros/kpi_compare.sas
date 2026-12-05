/*---------------------------------------------------------------------------
  Program: kpi_compare.sas
  Purpose: %kpi_compare(criterion=): PROC COMPARE of MART.KPI_SAS against the pandas KPIs.
  Notes:   The orchestrator uploads the pandas values as WORK.KPI_PY first (plan section 5.6).
           The result code of PROC COMPARE is left in the global macro variable
           &kpi_compare_rc; 0 means the two tables are identical. One criterion applies to
           every KPI here, so the per-KPI tolerances are checked in Python.
---------------------------------------------------------------------------*/
%macro kpi_compare(criterion=0.0001);
    %global kpi_compare_rc;

    proc sort data=mart.kpi_sas out=work.kpi_base;
        by kpi year bucket;
    run;

    proc sort data=work.kpi_py out=work.kpi_comp;
        by kpi year bucket;
    run;

    proc compare base=work.kpi_base compare=work.kpi_comp
                 method=absolute criterion=&criterion noprint;
        id kpi year bucket;
        var value;
    run;
    %let kpi_compare_rc = &sysinfo;
%mend kpi_compare;
