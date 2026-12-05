/*---------------------------------------------------------------------------
  Program: load_inpatient.sas
  Purpose: %load_inpatient: read the 2008-2010 inpatient claims CSV into RAW.INPATIENT.
  Notes:   Needs &home (the synpuf folder on the SAS server) and &sample; RAW must be assigned.
           Claim ids, provider ids and every diagnosis, procedure and HCPCS code are character.
           All 45 HCPCS columns are empty in this file; kept so RAW mirrors the CSV.
---------------------------------------------------------------------------*/
%macro load_inpatient;
data raw.inpatient;
    infile "&home/raw_csv/DE1_0_2008_to_2010_Inpatient_Claims_Sample_&sample..csv"
        dsd firstobs=2 truncover termstr=crlf;
    length DESYNPUF_ID $16
           CLM_ID $15
           PRVDR_NUM $6
           AT_PHYSN_NPI OP_PHYSN_NPI OT_PHYSN_NPI $10
           ADMTNG_ICD9_DGNS_CD $5
           CLM_DRG_CD $3
           ICD9_DGNS_CD_1-ICD9_DGNS_CD_10 $5
           ICD9_PRCDR_CD_1-ICD9_PRCDR_CD_6 $5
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
          CLM_ADMSN_DT
          ADMTNG_ICD9_DGNS_CD $
          CLM_PASS_THRU_PER_DIEM_AMT
          NCH_BENE_IP_DDCTBL_AMT
          NCH_BENE_PTA_COINSRNC_LBLTY_AM
          NCH_BENE_BLOOD_DDCTBL_LBLTY_AM
          CLM_UTLZTN_DAY_CNT
          NCH_BENE_DSCHRG_DT
          CLM_DRG_CD $
          ICD9_DGNS_CD_1-ICD9_DGNS_CD_10 $
          ICD9_PRCDR_CD_1-ICD9_PRCDR_CD_6 $
          HCPCS_CD_1-HCPCS_CD_45 $;
run;
%mend load_inpatient;
