/*---------------------------------------------------------------------------
  Program: mart_readmit_30.sas
  Purpose: %mart_readmit_30: build MART.READMIT_30, one row per inpatient stay with a readmit flag.
  Notes:   Follows docs/kpis.md K4: READMIT = 1 when the same beneficiary has any other stay admitted
           1 to 30 days after this discharge. YEAR is the discharge year. A self-join is used because
           stays overlap; LAG (the plan's suggestion) undercounts.
---------------------------------------------------------------------------*/
%macro mart_readmit_30;
proc sql;
    create table mart.readmit_30 as
    select a.CLM_ID, a.DESYNPUF_ID, a.CLM_ADMSN_DT, a.NCH_BENE_DSCHRG_DT,
           year(a.NCH_BENE_DSCHRG_DT) as YEAR,
           max(case when b.CLM_ADMSN_DT - a.NCH_BENE_DSCHRG_DT between 1 and 30
                    then 1 else 0 end) as READMIT
    from stage.ip_claims as a
         inner join stage.ip_claims as b
         on a.DESYNPUF_ID = b.DESYNPUF_ID
    group by a.CLM_ID, a.DESYNPUF_ID, a.CLM_ADMSN_DT, a.NCH_BENE_DSCHRG_DT;
quit;
%mend mart_readmit_30;
