/*---------------------------------------------------------------------------
  Program: 10_stage.sas
  Purpose: Read CSVs into RAW, then type dates, standardize codes and dedupe into STAGE.
  Notes:   By hand, run every file in sas/macros/ first; `python -m pipeline run` does that itself.
---------------------------------------------------------------------------*/
%load_bene(2008)
%load_bene(2009)
%load_bene(2010)
%load_inpatient
%load_outpatient

%stage_bene
%stage_inpatient
%stage_outpatient
