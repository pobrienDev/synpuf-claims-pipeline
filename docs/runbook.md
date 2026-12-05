# Runbook

How to set the pipeline up, run it, read a failure and keep the SAS server tidy.

## First-time setup

1. **SAS account.** Create a free SAS OnDemand for Academics (ODA) account and note your home
   region (shown on the ODA dashboard) and your home folder (in SAS Studio, right-click
   *Files (Home)* and choose *Properties*; it looks like `/home/u00000000`).
2. **Java.** saspy needs Java on this machine. `java -version` must print a version.
3. **Python environment.**

   ```bash
   python3 -m venv .venv
   ```

   ```bash
   .venv/bin/pip install -e ".[dev]"
   ```

4. **Commit guard.**

   ```bash
   git config core.hooksPath .githooks
   ```

5. **saspy profile.** Create `~/.config/saspy/sascfg_personal.py` with a profile named `oda`,
   following SAS's "ODA saspy configuration" page for your region (host names, port 8591,
   the path to Java, and `authkey: 'oda'`). It holds no password.
6. **Login.** Put your ODA login in the file `~/.authinfo`, in the one-line format the same SAS page
   shows for the `oda` key, and make the file private:

   ```bash
   chmod 600 ~/.authinfo
   ```

7. **Your ODA folder.** Create `config/pipeline.local.yaml` (gitignored) with your real home:

   ```yaml
   sas:
     home: /home/u00000000/synpuf
   ```

8. **Test the connection**, then run:

   ```bash
   .venv/bin/python -c "import saspy; s = saspy.SASsession(cfgname='oda'); s.endsas()"
   ```

The profile, the login file and the local config all live outside git, and the commit guard
refuses them. The first `run` downloads the CMS files (48 MB) and uploads the CSVs (219 MB),
which takes a few minutes; later runs skip both.

## Running the pipeline

```bash
.venv/bin/python -m pipeline run
```

See the README for the steps and exit codes. To rerun one layer:

```bash
.venv/bin/python -m pipeline stage
```

```bash
.venv/bin/python -m pipeline mart
```

```bash
.venv/bin/python -m pipeline qa
```

To rewrite the reports only (this reconciles the KPIs again first, about 45 seconds):

```bash
.venv/bin/python -m pipeline report
```

The Excel and PDF files land in `reports/`. Add `--year 2010` for another year. For single
states, list their codes under `report.states` in `config/pipeline.yaml`, in quotes (`'05'`).

## Reading a failed run

The last lines of output give the exit code, the reason, and the path of the manifest.
Open `runs/<run_id>/manifest.json` and find the step whose status is `failed`.

- **Exit 3, log gate.** The blocking log lines are printed. The full log is
  `runs/<run_id>/<step>.log`. Fix the SAS code; add a line to `config/log_allowlist.txt`
  only for a message known to be harmless.
- **Exit 2, QA.** The failing checks are printed and saved in `runs/<run_id>/qa_results.csv`.
  Limits are in the `qa` section of `config/pipeline.yaml`.
- **Exit 4, reconciliation.** The differing KPIs are printed and saved in
  `runs/<run_id>/reconciliation.csv`. `docs/kpis.md` decides which side is wrong.
- **Exit 1 in the report step.** A report file was not written, or it contained the server
  account name and was deleted. Read `runs/<run_id>/report.log`.
- **Exit 5, connection.** Check the ODA status page, then your saspy profile and login file.

## Running the SAS programs by hand in SAS Studio

The five CSVs must already be in `synpuf/raw_csv` on the SAS server. Paste and run these files in
this order, in one program tab:

1. `sas/local_defaults.sas` - sets `&home` and `&sample`.
2. `sas/00_setup.sas` - assigns the RAW, STAGE, MART and QA libraries and builds the formats.
3. Every file in `sas/macros/` - defines the macros.
4. `sas/10_stage.sas` - loads RAW and builds STAGE.
5. `sas/20_mart.sas` - builds the MART tables and `MART.KPI_SAS`.
6. `sas/30_qa.sas` - runs the QA checks into `QA.RESULTS` (44 rows, all `PASS` expected).
7. `sas/40_report.sas` - writes the report files to `synpuf/reports`. Create that folder first.
   Run by hand, the reconciliation sheet only says that the reconciliation was not run.

Expected row counts: `RAW.BENE_2008` 116,352; `RAW.BENE_2009` 114,538; `RAW.BENE_2010` 112,754;
`RAW.INPATIENT` 66,773; `RAW.OUTPATIENT` 790,790; `STAGE.BENE_YEAR` 343,644; `STAGE.IP_CLAIMS` 66,705;
`STAGE.OP_CLAIMS` 779,815; `MART.KPI_SAS` 24. The whole run takes about ten seconds.

Download the log as HTML and check it:

```bash
.venv/bin/python -m pipeline gate ~/Downloads/"Program 1-log.html"
```

To compare the SAS KPIs with pandas, save `MART.KPI_SAS` as a CSV with the columns `kpi`, `year`,
`bucket`, `value` (in `data/`, which is gitignored) and run:

```bash
.venv/bin/python -m pipeline reconcile --sas-kpis data/kpi_sas.csv
```

## Checking that the checks still work

```bash
.venv/bin/python tools/fault_tests.py
```

Plants four bugs one at a time and confirms each is caught, then rebuilds the tables with a
clean run (about four minutes). See `docs/fault_tests.md`.

## Freeing ODA storage

ODA allows 5 GB per account. The pipeline uses well under 1 GB: 219 MB of CSVs in
`synpuf/raw_csv` plus the compressed RAW, STAGE and MART tables. To see the sizes, open
`synpuf` under *Files (Home)* in SAS Studio and look at each folder's *Properties*.

Everything on the server can be rebuilt, so anything may be deleted. In order of size:

1. **The uploaded CSVs** (`synpuf/raw_csv`). Delete the files in SAS Studio. The next `run`
   uploads them again from `data/raw` on this machine.
2. **The RAW tables**, once STAGE is built. In SAS Studio, after `local_defaults.sas` and
   `00_setup.sas`:

   ```sas
   proc datasets library=raw kill nolist;
   quit;
   ```

   The next `run` or `stage` rebuilds them from the CSVs.
3. **Old reports** in `synpuf/reports`. Copies are already in `reports/` on this machine.

`runs/` and `reports/` on this machine grow by a few hundred kilobytes per run and can be
deleted at any time.
