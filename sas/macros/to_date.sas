/*---------------------------------------------------------------------------
  Program: to_date.sas
  Purpose: %to_date(var): turn a YYYYMMDD number into a SAS date, in place. Use inside a DATA step.
  Notes:   Missing stays missing. The variable gets the DATE9. format.
---------------------------------------------------------------------------*/
%macro to_date(var);
    if not missing(&var) then &var = input(put(&var, 8.), yymmdd8.);
    format &var date9.;
%mend to_date;
