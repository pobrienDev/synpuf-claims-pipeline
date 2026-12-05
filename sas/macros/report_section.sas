/*---------------------------------------------------------------------------
  Program: report_section.sas
  Purpose: %report_section(name): start a new section of the report.
  Notes:   Used by %run_report. Starts a new PDF page and a new Excel sheet called &name; everything
           written until the next call lands on that page and sheet.
---------------------------------------------------------------------------*/
%macro report_section(name);
    ods pdf startpage=now;
    ods excel options(sheet_interval='now' sheet_name="&name");
%mend report_section;
