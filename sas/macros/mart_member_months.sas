/*---------------------------------------------------------------------------
  Program: mart_member_months.sas
  Purpose: %mart_member_months: build MART.MEMBER_MONTHS, one row per state per year.
  Notes:   Enrollees, Part A member-months and deaths. Needs MART.BENE_YEAR.
---------------------------------------------------------------------------*/
%macro mart_member_months;
proc sql;
    create table mart.member_months as
    select SP_STATE_CODE, YEAR,
           count(distinct DESYNPUF_ID)  as ENROLLEES,
           sum(BENE_HI_CVRAGE_TOT_MONS) as MEMBER_MONTHS,
           sum(DIED)                    as DEATHS
    from mart.bene_year
    group by SP_STATE_CODE, YEAR;
quit;
%mend mart_member_months;
