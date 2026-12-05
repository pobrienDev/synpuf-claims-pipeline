/*---------------------------------------------------------------------------
  Program: mart_kpi.sas
  Purpose: %mart_kpi: build MART.KPI_SAS, KPIs K1-K5 in the shape agreed in docs/kpis.md.
  Notes:   Columns kpi, year, bucket, value; eight rows per year. Needs the other MART tables.
           The cross join pairs every year with every bucket on purpose, so SAS logs a
           Cartesian product NOTE. A zero denominator gives a missing value.
---------------------------------------------------------------------------*/
%macro mart_kpi;
data work.buckets;
    length bucket $3;
    do bucket = '0', '1-2', '3-4', '5+';
        output;
    end;
run;

proc sql;
    create table work.years as
    select YEAR as year,
           count(distinct DESYNPUF_ID)  as enrollees,
           sum(BENE_HI_CVRAGE_TOT_MONS) as member_months
    from mart.bene_year
    group by YEAR;

    create table work.admits as
    select year(CLM_ADMSN_DT) as year, count(*) as admits
    from stage.ip_claims
    group by calculated year;

    create table work.readmits as
    select YEAR as year, mean(READMIT) as rate
    from mart.readmit_30
    group by YEAR;

    create table mart.kpi_sas as
    select 'K1' as kpi length=2, year, 'ALL' as bucket length=3, enrollees as value
    from work.years
    union all
    select 'K2', year, 'ALL', member_months
    from work.years
    union all
    select 'K3', y.year, 'ALL',
           case when y.member_months > 0
                then coalesce(a.admits, 0) * 1000 / (y.member_months / 12) end
    from work.years as y left join work.admits as a on y.year = a.year
    union all
    select 'K4', y.year, 'ALL', r.rate
    from work.years as y left join work.readmits as r on y.year = r.year
    union all
    select 'K5', y.year, b.bucket, c.PMPM
    from work.years as y
         cross join work.buckets as b
         left join mart.cost_by_chronic as c
         on y.year = c.YEAR and b.bucket = c.CHRONIC_BUCKET
    order by kpi, year, bucket;
quit;
%mend mart_kpi;
