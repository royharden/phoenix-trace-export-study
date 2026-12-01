# Phoenix trace export study

This Python study ingests a synthetic support-ticket trace with Arize Phoenix, scores
two LLM spans for a fixed citation, and exports the spans and evaluations to a local
Parquet bundle. The tests verify that a save/load round trip preserves all four
spans, keeps the cited and uncited scores at 1 and 0, and joins evaluations by span
ID. Nothing in the study starts a server or calls a model.

## Run the checks

Use Python 3.12, Git, and a virtual environment. From the study directory, check
out the reference revision and install the local Phoenix source with pytest.

```sh
git clone https://github.com/Arize-ai/phoenix.git ../phoenix-reference
git -C ../phoenix-reference checkout --detach 035a04d34271d63fb905a302632e56545b4a5b0b
python -m pip install -e ../phoenix-reference pytest
```

Then run the suite from the study directory. The pin check verifies the actual
Git checkout and the location of the imported Phoenix module.

```sh
export OSI_PHOENIX_UPSTREAM=../phoenix-reference
export PHOENIX_TELEMETRY_ENABLED=false
export PHOENIX_ALLOW_EXTERNAL_RESOURCES=false
export OTEL_SDK_DISABLED=true
python -m pytest -q
```

In PowerShell, set the same environment variables this way.

```powershell
$env:OSI_PHOENIX_UPSTREAM = '../phoenix-reference'
$env:PHOENIX_TELEMETRY_ENABLED = 'false'
$env:PHOENIX_ALLOW_EXTERNAL_RESOURCES = 'false'
$env:OTEL_SDK_DISABLED = 'true'
python -m pytest -q
```

## Attribution

The study uses Arize AI's Phoenix source at commit
[035a04d34271d63fb905a302632e56545b4a5b0b](https://github.com/Arize-ai/phoenix/commit/035a04d34271d63fb905a302632e56545b4a5b0b).
Upstream declares version 21.0.0 at that revision. Arize's
[Elastic License 2.0](https://github.com/Arize-ai/phoenix/blob/035a04d34271d63fb905a302632e56545b4a5b0b/LICENSE)
and [IP notice](https://github.com/Arize-ai/phoenix/blob/035a04d34271d63fb905a302632e56545b4a5b0b/IP_NOTICE) apply
to the Phoenix dependency. The original study files retain their existing rights.
