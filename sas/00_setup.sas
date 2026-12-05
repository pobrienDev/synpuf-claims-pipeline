/*---------------------------------------------------------------------------
  Program: 00_setup.sas
  Purpose: Assign RAW, STAGE, MART and QA librefs, set options, build the format catalog.
  Notes:   Needs &home. Librefs and options are done; the format catalog comes with the stage layer.
---------------------------------------------------------------------------*/
options compress=yes;

libname raw   "&home/raw";
libname stage "&home/stage";
libname mart  "&home/mart";
libname qa    "&home/qa";
