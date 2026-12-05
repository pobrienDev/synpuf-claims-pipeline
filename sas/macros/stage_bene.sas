/*---------------------------------------------------------------------------
  Program: stage_bene.sas
  Purpose: %stage_bene: stack RAW.BENE_2008-2010 into STAGE.BENE_YEAR, one row per beneficiary per year.
  Notes:   Adds YEAR, converts dates, recodes the 11 chronic flags from 1/2 to 1/0, attaches formats and
           drops exact duplicate rows (PROC SORT writes the count to the log).
           The flags are listed by name: SP_STATE_CODE shares the prefix but is not a flag.
---------------------------------------------------------------------------*/
%macro stage_bene;
data work.bene_all;
    set raw.bene_2008 raw.bene_2009 raw.bene_2010 indsname=source;
    YEAR = input(scan(source, -1, '_'), 4.);

    %to_date(BENE_BIRTH_DT)
    %to_date(BENE_DEATH_DT)

    array flags{11} SP_ALZHDMTA SP_CHF SP_CHRNKIDN SP_CNCR SP_COPD SP_DEPRESSN
                    SP_DIABETES SP_ISCHMCHT SP_OSTEOPRS SP_RA_OA SP_STRKETIA;
    do i = 1 to 11;
        if flags{i} = 2 then flags{i} = 0;
    end;
    drop i;

    format BENE_SEX_IDENT_CD sex. BENE_RACE_CD race. SP_STATE_CODE $state.;
run;

proc sort data=work.bene_all out=stage.bene_year nodupkey;
    by YEAR DESYNPUF_ID _all_;
run;
%mend stage_bene;
