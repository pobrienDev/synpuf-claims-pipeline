/*---------------------------------------------------------------------------
  Program: run_report.sas
  Purpose: %run_report(year=, state=): write the Excel and PDF report for one year and state.
  Notes:   Plan section 5.7. state=all covers every state; otherwise give an SP_STATE_CODE such as 05.
           Files go to &home/reports/synpuf_report_<year>_<state>.xlsx and .pdf. Needs the MART tables
           and QA.RESULTS. The reconciliation section needs WORK.KPI_RECON, which the orchestrator
           uploads; without it the section says so. The author is set by hand so that the files
           do not carry the server user id. With a state, a stay is counted in the state the
           beneficiary lived in during the discharge year.
---------------------------------------------------------------------------*/
%macro run_report(year=, state=all);
    %local where_state state_name state_label base;
    %let state = %lowcase(&state);
    %if &state = all %then %do;
        %let where_state = 1;
        %let state_label = All states;
    %end;
    %else %do;
        %let where_state = SP_STATE_CODE = "&state";
        %let state_name = %sysfunc(putc(&state, $state.));
        %let state_label = State &state_name, code &state;
    %end;
    %let base = &home/reports/synpuf_report_&year._&state;

    /* ---- the numbers behind each section ---- */
    proc format;
        value ageband low -< 65 = 'Under 65'
                      65  -< 75 = '65 to 74'
                      75  -< 85 = '75 to 84'
                      85 - high = '85 and over';
    run;

    proc sql;
        create table work.rpt_trend as
        select m.YEAR,
               sum(m.ENROLLEES)     as ENROLLEES,
               sum(m.MEMBER_MONTHS) as MEMBER_MONTHS,
               sum(m.DEATHS)        as DEATHS,
               sum(u.ADMITS)        as ADMITS,
               case when calculated MEMBER_MONTHS > 0
                    then calculated ADMITS * 1000 / (calculated MEMBER_MONTHS / 12)
                    else .
               end                  as ADMITS_PER_1000
        from (select * from mart.member_months where &where_state) as m
             inner join mart.ip_util as u
             on m.SP_STATE_CODE = u.SP_STATE_CODE and m.YEAR = u.YEAR
        group by m.YEAR
        order by m.YEAR;

        create table work.rpt_ip as
        select SP_STATE_CODE, ADMITS, ADMITS_PER_1000, AVG_LOS, AVG_PMT
        from mart.ip_util
        where YEAR = &year and &where_state
        order by SP_STATE_CODE;

        create table work.rpt_readmit as
        select r.YEAR,
               count(*)        as INDEX_STAYS,
               sum(r.READMIT)  as READMITTED,
               mean(r.READMIT) as READMIT_RATE
        from mart.readmit_30 as r
        %if &state ne all %then %do;
             inner join (select DESYNPUF_ID, YEAR from mart.bene_year where &where_state) as b
             on r.DESYNPUF_ID = b.DESYNPUF_ID and r.YEAR = b.YEAR
        %end;
        group by r.YEAR
        order by r.YEAR;

        create table work.rpt_tables as
        select libname, memname, nobs
        from dictionary.tables
        where libname in ('RAW', 'STAGE', 'MART', 'QA') and memtype = 'DATA'
        order by libname, memname;
    quit;

    proc means data=mart.bene_year(where=(YEAR = &year and &where_state)) noprint nway;
        class CHRONIC_BUCKET;
        var TOTAL_REIMB BENE_HI_CVRAGE_TOT_MONS;
        output out=work.rpt_cost_stats(drop=_type_ rename=(_freq_=MEMBERS))
               sum(TOTAL_REIMB)=COST
               sum(BENE_HI_CVRAGE_TOT_MONS)=MEMBER_MONTHS
               mean(TOTAL_REIMB)=MEAN_COST
               median(TOTAL_REIMB)=MEDIAN_COST;
    run;

    data work.rpt_cost;
        set work.rpt_cost_stats;
        if MEMBER_MONTHS > 0 then PMPM = COST / MEMBER_MONTHS;
    run;

    data work.rpt_meta;
        length ITEM $24 VALUE $60;
        ITEM = 'Run id';           VALUE = "&run_id";                    output;
        ITEM = 'Report year';      VALUE = "&year";                      output;
        ITEM = 'Geography';        VALUE = "&state_label";               output;
        ITEM = 'DE-SynPUF sample'; VALUE = "&sample";                    output;
        ITEM = 'SAS version';      VALUE = "&sysvlong";                  output;
        ITEM = 'Written';          VALUE = put(datetime(), datetime20.); output;
    run;

    /* ---- open the two files ---- */
    ods listing close;
    ods graphics / reset width=6in height=3.5in imagefmt=png;
    options nodate nonumber;
    title;
    footnote "SynPUF Claims Pipeline, run &run_id.. Synthetic data: CMS DE-SynPUF sample &sample..";

    ods pdf file="&base..pdf" startpage=no
            author="synpuf-claims-pipeline" title="SynPUF claims report &year";

    proc odstext;
        p "SynPUF Claims Report" / style=[font_size=28pt font_weight=bold just=c];
        p "Report year &year" / style=[font_size=18pt just=c];
        p "&state_label" / style=[font_size=18pt just=c];
        p "Run &run_id" / style=[font_size=12pt just=c];
        p "Built from the CMS DE-SynPUF synthetic Medicare claims files. Every figure is synthetic; none describes a real person or a real trend."
          / style=[font_size=11pt just=c];
    run;

    ods excel file="&base..xlsx" author="synpuf-claims-pipeline" title="SynPUF claims report &year"
              options(sheet_name='Enrollment' sheet_interval='none' embedded_titles='yes'
                      embedded_footnotes='yes');
    ods pdf startpage=now;

    /* ---- 1. enrollment ---- */
    title "Enrollment by year: &state_label";
    proc report data=work.rpt_trend;
        column YEAR ENROLLEES MEMBER_MONTHS DEATHS;
        define YEAR          / display 'Year';
        define ENROLLEES     / display 'Enrollees' format=comma12.;
        define MEMBER_MONTHS / display 'Part A member-months' format=comma14.;
        define DEATHS        / display 'Deaths' format=comma10.;
    run;

    title;
    proc odstext;
        p "Enrollees in &year by sex and age at year end: &state_label" / style=[font_weight=bold font_size=11pt just=c];
    run;
    proc report data=mart.bene_year(where=(YEAR = &year and &where_state));
        column BENE_SEX_IDENT_CD AGE n BENE_HI_CVRAGE_TOT_MONS;
        define BENE_SEX_IDENT_CD       / group 'Sex' format=sex. order=internal;
        define AGE                     / group 'Age' format=ageband. order=internal;
        define n                       / 'Enrollees' format=comma12.;
        define BENE_HI_CVRAGE_TOT_MONS / analysis sum 'Part A member-months' format=comma14.;
    run;

    /* ---- 2. inpatient utilization ---- */
    %report_section(Inpatient)
    title "Inpatient admissions per 1,000 members by year: &state_label";
    proc sgplot data=work.rpt_trend;
        vbar YEAR / response=ADMITS_PER_1000 datalabel;
        format ADMITS_PER_1000 8.1;
        xaxis label='Year';
        yaxis label='Admissions per 1,000';
    run;

    title;
    proc odstext;
        p "Inpatient use in &year by state: &state_label" / style=[font_weight=bold font_size=11pt just=c];
    run;
    proc report data=work.rpt_ip;
        column SP_STATE_CODE ADMITS ADMITS_PER_1000 AVG_LOS AVG_PMT;
        define SP_STATE_CODE   / display 'State' format=$state.;
        define ADMITS          / display 'Admissions' format=comma10.;
        define ADMITS_PER_1000 / display 'Admissions per 1,000' format=8.1;
        define AVG_LOS         / display 'Average stay, days' format=8.2;
        define AVG_PMT         / display 'Average payment' format=dollar12.2;
    run;

    /* ---- 3. readmissions ---- */
    %report_section(Readmissions)
    title "30-day readmissions by discharge year: &state_label";
    proc report data=work.rpt_readmit;
        column YEAR INDEX_STAYS READMITTED READMIT_RATE;
        define YEAR         / display 'Discharge year';
        define INDEX_STAYS  / display 'Index stays' format=comma10.;
        define READMITTED   / display 'Readmitted in 1 to 30 days' format=comma10.;
        define READMIT_RATE / display 'Readmit rate' format=percent8.2;
    run;

    /* ---- 4. cost by chronic bucket ---- */
    %report_section(Cost)
    title "Cost per member per month in &year by number of chronic conditions: &state_label";
    proc sgplot data=work.rpt_cost;
        vbar CHRONIC_BUCKET / response=PMPM datalabel;
        format PMPM dollar10.2;
        xaxis label='Chronic conditions';
        yaxis label='Cost per member per month';
    run;

    title;
    proc report data=work.rpt_cost;
        column CHRONIC_BUCKET MEMBERS MEMBER_MONTHS COST PMPM MEAN_COST MEDIAN_COST;
        define CHRONIC_BUCKET / display 'Chronic conditions';
        define MEMBERS        / display 'Members' format=comma10.;
        define MEMBER_MONTHS  / display 'Part A member-months' format=comma14.;
        define COST           / display 'Total cost' format=dollar16.;
        define PMPM           / display 'Cost per member per month' format=dollar10.2;
        define MEAN_COST      / display 'Mean cost per member' format=dollar12.2;
        define MEDIAN_COST    / display 'Median cost per member' format=dollar12.2;
    run;

    /* ---- 5. QA results ---- */
    %report_section(QA)
    title "Data quality checks";
    proc report data=qa.results;
        column TABLE CHECK STATUS DETAIL RUN_ID;
        define TABLE  / display 'Table';
        define CHECK  / display 'Check';
        define STATUS / display 'Status';
        define DETAIL / display 'Detail';
        define RUN_ID / display 'Checked in run';
        compute STATUS;
            if STATUS ne 'PASS' then call define(_row_, 'style', 'style=[background=lightred]');
        endcomp;
    run;

    /* ---- 6. reconciliation ---- */
    %report_section(Reconciliation)
    title "KPI values: SAS compared with pandas";
    %if %sysfunc(exist(work.kpi_recon)) %then %do;
        proc report data=work.kpi_recon;
            column kpi year bucket sas pandas diff tolerance status;
            define kpi       / display 'KPI';
            define year      / display 'Year';
            define bucket    / display 'Bucket';
            define sas       / display 'SAS' format=comma16.4;
            define pandas    / display 'pandas' format=comma16.4;
            define diff      / display 'Difference' format=best12.;
            define tolerance / display 'Tolerance' format=best8.;
            define status    / display 'Status';
            compute status;
                if status ne 'PASS' then
                    call define(_row_, 'style', 'style=[background=lightred]');
            endcomp;
        run;
    %end;
    %else %do;
        proc odstext;
            p "The reconciliation was not run in this SAS session, so there is no table to show.";
        run;
    %end;

    /* ---- 7. run details ---- */
    %report_section(Run details)
    title "Run details";
    proc report data=work.rpt_meta;
        column ITEM VALUE;
        define ITEM  / display 'Item';
        define VALUE / display 'Value';
    run;

    title;
    proc odstext;
        p "Rows in each table" / style=[font_weight=bold font_size=11pt just=c];
    run;
    proc report data=work.rpt_tables;
        column libname memname nobs;
        define libname / display 'Library';
        define memname / display 'Table';
        define nobs    / display 'Rows' format=comma12.;
    run;

    ods excel close;
    ods pdf close;
    ods listing;
    title;
    footnote;
%mend run_report;
