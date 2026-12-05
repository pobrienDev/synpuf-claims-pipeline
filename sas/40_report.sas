/*---------------------------------------------------------------------------
  Program: 40_report.sas
  Purpose: Write the ODS Excel and PDF reports with %run_report.
  Notes:   Run after 30_qa.sas. &report_year and &report_state come from config/pipeline.yaml (or
           local_defaults.sas by hand). The orchestrator runs this once per state in report.states.
---------------------------------------------------------------------------*/
%run_report(year=&report_year, state=&report_state)
