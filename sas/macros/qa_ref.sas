/*---------------------------------------------------------------------------
  Program: qa_ref.sas
  Purpose: %qa_ref(ds=, key=, parent=): fail when a key value in ds has no match in the parent table.
  Notes:   Uses a join on the parent's distinct keys; a correlated subquery is far too slow here.
---------------------------------------------------------------------------*/
%macro qa_ref(ds=, key=, parent=);
    %local orphans;
    proc sql noprint;
        select count(*) into :orphans trimmed
        from &ds as c
             left join (select distinct &key from &parent) as p
             on c.&key = p.&key
        where p.&key is null;
    quit;
    %qa_log(&ds, REF_&key, %eval(&orphans = 0), &orphans rows with no match in %upcase(&parent))
%mend qa_ref;
