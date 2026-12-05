/*---------------------------------------------------------------------------
  Program: stage_outpatient.sas
  Purpose: %stage_outpatient: collapse RAW.OUTPATIENT to STAGE.OP_CLAIMS, one row per CLM_ID.
  Notes:   Payment is summed over segments. Other columns come from the lowest-numbered segment.
           278 claims have no segment 1, so no CLM_FROM_DT; their YEAR is left missing.
           Exact duplicate rows are dropped first.
---------------------------------------------------------------------------*/
%macro stage_outpatient;
proc sort data=raw.outpatient out=work.op_rows nodupkey;
    by CLM_ID SEGMENT _all_;
run;

proc sql;
    create table work.op_totals as
    select CLM_ID,
           count(*)         as SEGMENTS,
           sum(CLM_PMT_AMT) as PMT_AMT
    from work.op_rows
    group by CLM_ID
    order by CLM_ID;
quit;

data stage.op_claims;
    merge work.op_rows(keep=DESYNPUF_ID CLM_ID CLM_FROM_DT CLM_THRU_DT PRVDR_NUM ICD9_DGNS_CD_1)
          work.op_totals;
    by CLM_ID;
    if first.CLM_ID;

    CLM_PMT_AMT = PMT_AMT;
    drop PMT_AMT;

    %to_date(CLM_FROM_DT)
    %to_date(CLM_THRU_DT)
    if not missing(CLM_FROM_DT) then YEAR = year(CLM_FROM_DT);
run;
%mend stage_outpatient;
