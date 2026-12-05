/*---------------------------------------------------------------------------
  Program: mart_bene_year.sas
  Purpose: %mart_bene_year: build MART.BENE_YEAR, one row per beneficiary per year.
  Notes:   Adds age at year end, a died flag, the chronic-condition count and bucket (docs/kpis.md)
           and total reimbursement (inpatient + outpatient + carrier).
---------------------------------------------------------------------------*/
%macro mart_bene_year;
data mart.bene_year;
    set stage.bene_year;
    length CHRONIC_BUCKET $3;

    AGE = floor(yrdif(BENE_BIRTH_DT, mdy(12, 31, YEAR), 'AGE'));
    DIED = not missing(BENE_DEATH_DT);

    CHRONIC_CNT = sum(SP_ALZHDMTA, SP_CHF, SP_CHRNKIDN, SP_CNCR, SP_COPD, SP_DEPRESSN,
                      SP_DIABETES, SP_ISCHMCHT, SP_OSTEOPRS, SP_RA_OA, SP_STRKETIA);
    if      CHRONIC_CNT = 0  then CHRONIC_BUCKET = '0';
    else if CHRONIC_CNT <= 2 then CHRONIC_BUCKET = '1-2';
    else if CHRONIC_CNT <= 4 then CHRONIC_BUCKET = '3-4';
    else                          CHRONIC_BUCKET = '5+';

    TOTAL_REIMB = MEDREIMB_IP + MEDREIMB_OP + MEDREIMB_CAR;

    keep DESYNPUF_ID YEAR AGE DIED BENE_SEX_IDENT_CD BENE_RACE_CD SP_STATE_CODE
         BENE_HI_CVRAGE_TOT_MONS BENE_SMI_CVRAGE_TOT_MONS
         CHRONIC_CNT CHRONIC_BUCKET TOTAL_REIMB;
run;
%mend mart_bene_year;
