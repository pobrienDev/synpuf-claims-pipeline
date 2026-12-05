/*---------------------------------------------------------------------------
  Program: 20_mart.sas
  Purpose: Build the MART analysis tables and MART.KPI_SAS from STAGE.
  Notes:   Run after 10_stage.sas. Until the autocall library is wired up, run every file in sas/macros/ first.
---------------------------------------------------------------------------*/
%mart_bene_year
%mart_member_months
%mart_readmit_30
%mart_ip_util
%mart_cost_by_chronic
%mart_kpi
