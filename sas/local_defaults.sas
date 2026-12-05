/*---------------------------------------------------------------------------
  Program: local_defaults.sas
  Purpose: Macro variable defaults for running the programs by hand in SAS Studio.
  Notes:   Run this first, then 00_setup.sas. The Python orchestrator sets the same variables itself
           (ADR-06), so anything already set is left alone. %sysget(HOME) asks the server for the
           home folder, so no user id is written here.
---------------------------------------------------------------------------*/
%macro default(name, value);
    %if not %symexist(&name) %then %do;
        %global &name;
        %let &name = &value;
    %end;
%mend default;

%default(home, %sysget(HOME)/synpuf)
%default(sample, 1)
