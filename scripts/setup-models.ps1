# Downloads the pinned models that Groundwork checks with, into the Hugging Face cache that the
# application reads: MiniCheck-Flan-T5-Large, the prompt-injection classifier and bge-small-en-v1.5.
# Safe to run again: a model already cached with matching SHA-256 is not downloaded or touched.
# Installs no Python packages; run "uv sync --project backend" once before it.
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    Write-Error "Groundwork's Python environment isn't there yet. Run 'uv sync --project backend' first, then this script again."
    exit 1
}
& $python -m groundwork.setup_models
exit $LASTEXITCODE
