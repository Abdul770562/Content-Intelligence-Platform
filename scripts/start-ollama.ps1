# Starts the local model runtime for Groundwork: this computer only, cloud features off.
# Settings apply to this process only. Stop it with Ctrl+C.
$root = Join-Path $env:LOCALAPPDATA 'Groundwork'
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_MODELS = Join-Path $root 'models'
$env:OLLAMA_CONTEXT_LENGTH = '16384'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:OLLAMA_MAX_LOADED_MODELS = '1'
$env:OLLAMA_KV_CACHE_DISK_SIZE = '0'  # don't write source text to a cache on disk
& (Join-Path $root 'ollama\ollama.exe') serve
