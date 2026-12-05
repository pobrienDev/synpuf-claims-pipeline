/*---------------------------------------------------------------------------
  Program: 30_qa.sas
  Purpose: Run %qa_check on every STAGE and MART table; results go to QA.RESULTS.
  Notes:   Run after 20_mart.sas. Limits come from the &qa_ macro variables (config/pipeline.yaml, or
           local_defaults.sas by hand). Every check must be PASS for the run to succeed.
---------------------------------------------------------------------------*/
%qa_init

%qa_check(ds=stage.bene_year, key=DESYNPUF_ID YEAR, min_rows=&qa_min_rows_bene,
          not_null=DESYNPUF_ID YEAR BENE_BIRTH_DT)
%qa_trend(ds=stage.bene_year, by=YEAR, max_change_pct=&qa_max_yoy_change)

%qa_check(ds=stage.ip_claims, key=CLM_ID, min_rows=&qa_min_rows_ip,
          not_null=DESYNPUF_ID CLM_ID CLM_FROM_DT CLM_ADMSN_DT NCH_BENE_DSCHRG_DT)
%qa_range(ds=stage.ip_claims, var=CLM_PMT_AMT, min=0, max_bad_pct=&qa_max_negative_pct)
%qa_ref(ds=stage.ip_claims, key=DESYNPUF_ID, parent=stage.bene_year)

%qa_check(ds=stage.op_claims, key=CLM_ID, not_null=DESYNPUF_ID CLM_ID)
%qa_not_null(ds=stage.op_claims, vars=CLM_FROM_DT, max_null_pct=&qa_max_null_from_dt)
%qa_range(ds=stage.op_claims, var=CLM_PMT_AMT, min=0, max_bad_pct=&qa_max_negative_pct)
%qa_ref(ds=stage.op_claims, key=DESYNPUF_ID, parent=stage.bene_year)

%qa_check(ds=mart.bene_year, key=DESYNPUF_ID YEAR, min_rows=&qa_min_rows_bene,
          not_null=AGE CHRONIC_BUCKET)
%qa_range(ds=mart.bene_year, var=AGE, min=0, max=120)
%qa_range(ds=mart.bene_year, var=BENE_HI_CVRAGE_TOT_MONS, min=0, max=12)
%qa_range(ds=mart.bene_year, var=TOTAL_REIMB, min=0, max_bad_pct=&qa_max_negative_pct)

%qa_check(ds=mart.member_months, key=SP_STATE_CODE YEAR, not_null=MEMBER_MONTHS)
%qa_check(ds=mart.readmit_30, key=CLM_ID, min_rows=&qa_min_rows_ip, not_null=YEAR)
%qa_range(ds=mart.readmit_30, var=READMIT, min=0, max=1)
%qa_check(ds=mart.ip_util, key=SP_STATE_CODE YEAR)
%qa_check(ds=mart.cost_by_chronic, key=YEAR CHRONIC_BUCKET, not_null=PMPM)
%qa_check(ds=mart.kpi_sas, key=kpi year bucket, min_rows=24, not_null=value)

%qa_summary
