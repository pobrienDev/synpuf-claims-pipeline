/*---------------------------------------------------------------------------
  Program: load_outpatient.sas
  Purpose: %load_outpatient: read the 2008-2010 outpatient claims CSV into RAW.OUTPATIENT.
  Notes:   Needs &home (the synpuf folder on the SAS server) and &sample; RAW must be assigned.
           Claim ids, provider ids and every diagnosis, procedure and HCPCS code are character.
---------------------------------------------------------------------------*/
%macro load_outpatient;
data raw.outpatient;
    infile "&home/raw_csv/DE1_0_2008_to_2010_Outpatient_Claims_Sample_&sample..csv"
        dsd firstobs=2 truncover termstr=crlf;
    length DESYNPUF_ID $16
           CLM_ID $15
           PRVDR_NUM $6
           AT_PHYSN_NPI OP_PHYSN_NPI OT_PHYSN_NPI $10
           ICD9_DGNS_CD_1-ICD9_DGNS_CD_10 $5
           ICD9_PRCDR_CD_1-ICD9_PRCDR_CD_6 $5
           ADMTNG_ICD9_DGNS_CD $5
           HCPCS_CD_1-HCPCS_CD_45 $5;
    input DESYNPUF_ID $
          CLM_ID $
          SEGMENT
          CLM_FROM_DT
          CLM_THRU_DT
          PRVDR_NUM $
          CLM_PMT_AMT
          NCH_PRMRY_PYR_CLM_PD_AMT
          AT_PHYSN_NPI $
          OP_PHYSN_NPI $
          OT_PHYSN_NPI $
          NCH_BENE_BLOOD_DDCTBL_LBLTY_AM
          ICD9_DGNS_CD_1-ICD9_DGNS_CD_10 $
          ICD9_PRCDR_CD_1-ICD9_PRCDR_CD_6 $
          NCH_BENE_PTB_DDCTBL_AMT
          NCH_BENE_PTB_COINSRNC_AMT
          ADMTNG_ICD9_DGNS_CD $
          HCPCS_CD_1-HCPCS_CD_45 $;
run;
%mend load_outpatient;
