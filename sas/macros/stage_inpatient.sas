/*---------------------------------------------------------------------------
  Program: stage_inpatient.sas
  Purpose: %stage_inpatient: collapse RAW.INPATIENT to STAGE.IP_CLAIMS, one row per CLM_ID.
  Notes:   Follows docs/kpis.md: admission = earliest CLM_ADMSN_DT, discharge = latest NCH_BENE_DSCHRG_DT.
           Payment is summed over segments. Other columns come from the lowest-numbered segment.
           YEAR is the year of CLM_FROM_DT. Exact duplicate rows are dropped first.
---------------------------------------------------------------------------*/
%macro stage_inpatient;
proc sort data=raw.inpatient out=work.ip_rows nodupkey;
    by CLM_ID SEGMENT _all_;
run;

proc sql;
    create table work.ip_totals as
    select CLM_ID,
           count(*)                as SEGMENTS,
           min(CLM_ADMSN_DT)       as ADMSN_DT,
           max(NCH_BENE_DSCHRG_DT) as DSCHRG_DT,
           sum(CLM_PMT_AMT)        as PMT_AMT
    from work.ip_rows
    group by CLM_ID
    order by CLM_ID;
quit;

data stage.ip_claims;
    merge work.ip_rows(keep=DESYNPUF_ID CLM_ID CLM_FROM_DT CLM_THRU_DT PRVDR_NUM
                            CLM_UTLZTN_DAY_CNT CLM_DRG_CD ADMTNG_ICD9_DGNS_CD ICD9_DGNS_CD_1)
          work.ip_totals;
    by CLM_ID;
    if first.CLM_ID;

    CLM_ADMSN_DT       = ADMSN_DT;
    NCH_BENE_DSCHRG_DT = DSCHRG_DT;
    CLM_PMT_AMT        = PMT_AMT;
    drop ADMSN_DT DSCHRG_DT PMT_AMT;

    %to_date(CLM_FROM_DT)
    %to_date(CLM_THRU_DT)
    %to_date(CLM_ADMSN_DT)
    %to_date(NCH_BENE_DSCHRG_DT)
    YEAR = year(CLM_FROM_DT);
run;
%mend stage_inpatient;
