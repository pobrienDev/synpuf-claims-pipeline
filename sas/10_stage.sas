/*---------------------------------------------------------------------------
  Program: 10_stage.sas
  Purpose: Read CSVs into RAW, then type dates, standardize codes and dedupe into STAGE.
  Notes:   RAW load is done. The STAGE part is built in plan Phase 2.
           Until the autocall library is wired up, run the three files in sas/macros/ first.
---------------------------------------------------------------------------*/
%load_bene(2008)
%load_bene(2009)
%load_bene(2010)
%load_inpatient
%load_outpatient
