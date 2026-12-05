/*---------------------------------------------------------------------------
  Program: 20_mart.sas
  Purpose: Build the MART analysis tables and MART.KPI_SAS from STAGE.
  Notes:   Run after 10_stage.sas. By hand, run every file in sas/macros/ first; `python -m pipeline run` does that itself.
---------------------------------------------------------------------------*/
%mart_bene_year
%mart_member_months
%mart_readmit_30
%mart_ip_util
%mart_cost_by_chronic
%mart_kpi
