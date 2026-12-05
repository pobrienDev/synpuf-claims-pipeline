/*---------------------------------------------------------------------------
  Program: mart_cost_by_chronic.sas
  Purpose: %mart_cost_by_chronic: build MART.COST_BY_CHRONIC, cost by chronic bucket and year.
  Notes:   Needs MART.BENE_YEAR. PMPM = total reimbursement / Part A member-months.
---------------------------------------------------------------------------*/
%macro mart_cost_by_chronic;
proc means data=mart.bene_year noprint nway;
    class YEAR CHRONIC_BUCKET;
    var TOTAL_REIMB BENE_HI_CVRAGE_TOT_MONS;
    output out=work.cost_stats(drop=_type_ rename=(_freq_=MEMBERS))
           sum(TOTAL_REIMB)=COST
           sum(BENE_HI_CVRAGE_TOT_MONS)=MEMBER_MONTHS
           mean(TOTAL_REIMB)=MEAN_COST
           median(TOTAL_REIMB)=MEDIAN_COST;
run;

data mart.cost_by_chronic;
    set work.cost_stats;
    if MEMBER_MONTHS > 0 then PMPM = COST / MEMBER_MONTHS;
run;
%mend mart_cost_by_chronic;
