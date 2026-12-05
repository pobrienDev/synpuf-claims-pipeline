/*---------------------------------------------------------------------------
  Program: load_bene.sas
  Purpose: %load_bene(year): read one beneficiary summary CSV into RAW.BENE_<year>.
  Notes:   Needs &home (the synpuf folder on the SAS server) and &sample; RAW must be assigned.
           Codes that can start with a zero are character. Dates stay YYYYMMDD numbers; STAGE converts them.
---------------------------------------------------------------------------*/
%macro load_bene(year);
data raw.bene_&year;
    infile "&home/raw_csv/DE1_0_&year._Beneficiary_Summary_File_Sample_&sample..csv"
        dsd firstobs=2 truncover termstr=crlf;
    length DESYNPUF_ID    $16
           BENE_ESRD_IND  $1
           SP_STATE_CODE  $2
           BENE_COUNTY_CD $3;
    input DESYNPUF_ID $
          BENE_BIRTH_DT
          BENE_DEATH_DT
          BENE_SEX_IDENT_CD
          BENE_RACE_CD
          BENE_ESRD_IND $
          SP_STATE_CODE $
          BENE_COUNTY_CD $
          BENE_HI_CVRAGE_TOT_MONS
          BENE_SMI_CVRAGE_TOT_MONS
          BENE_HMO_CVRAGE_TOT_MONS
          PLAN_CVRG_MOS_NUM
          SP_ALZHDMTA SP_CHF SP_CHRNKIDN SP_CNCR SP_COPD SP_DEPRESSN
          SP_DIABETES SP_ISCHMCHT SP_OSTEOPRS SP_RA_OA SP_STRKETIA
          MEDREIMB_IP BENRES_IP PPPYMT_IP
          MEDREIMB_OP BENRES_OP PPPYMT_OP
          MEDREIMB_CAR BENRES_CAR PPPYMT_CAR;
run;
%mend load_bene;
