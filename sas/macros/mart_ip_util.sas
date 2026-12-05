/*---------------------------------------------------------------------------
  Program: mart_ip_util.sas
  Purpose: %mart_ip_util: build MART.IP_UTIL, inpatient use per state per year.
  Notes:   Needs MART.BENE_YEAR and MART.MEMBER_MONTHS. A stay is counted in its admission year and in
           the beneficiary's state for that year, so stays admitted in 2007 are not counted.
---------------------------------------------------------------------------*/
%macro mart_ip_util;
proc sql;
    create table work.ip_by_state as
    select b.SP_STATE_CODE, b.YEAR,
           count(*)                                    as ADMITS,
           mean(c.NCH_BENE_DSCHRG_DT - c.CLM_ADMSN_DT) as AVG_LOS,
           mean(c.CLM_PMT_AMT)                         as AVG_PMT
    from stage.ip_claims as c
         inner join mart.bene_year as b
         on c.DESYNPUF_ID = b.DESYNPUF_ID and year(c.CLM_ADMSN_DT) = b.YEAR
    group by b.SP_STATE_CODE, b.YEAR;

    create table mart.ip_util as
    select m.SP_STATE_CODE, m.YEAR,
           coalesce(u.ADMITS, 0) as ADMITS,
           case when m.MEMBER_MONTHS > 0
                then calculated ADMITS * 1000 / (m.MEMBER_MONTHS / 12) end as ADMITS_PER_1000,
           u.AVG_LOS, u.AVG_PMT
    from mart.member_months as m
         left join work.ip_by_state as u
         on m.SP_STATE_CODE = u.SP_STATE_CODE and m.YEAR = u.YEAR;
quit;
%mend mart_ip_util;
