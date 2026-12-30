# Free-tier constraints

**Rule: building, testing and demonstrating Contigence costs nothing and needs no payment card.**

## What is allowed

| Allowed | Not allowed |
|---|---|
| Open-source software that runs locally | Paid APIs, subscriptions or infrastructure |
| Open-weight models that run locally | Hosted model providers, including their free tiers |
| A free public GitHub repository | Free trials, temporary credits or promotional credits |
| Downloading packages and models | Any service that asks for a payment card |

The owner's rule is no reliance on paid model providers. This project applies it strictly: free tiers of those providers are excluded too, because their limits and terms can change and source material would leave the computer.

Internet access is needed to install packages and download models. After that, the app must work offline.

## Components

What Contigence v1 uses; every item is free and runs locally. Licences and sizes were read from official pages on 2026-12-13 unless noted. Check them again before installing.

| Need | Candidate | Download | Licence |
|---|---|---|---|
| Model runtime | [Ollama](https://docs.ollama.com/windows) 0.40.22, standalone zip | 1.8 GB; at least 4 GB of space | [MIT](https://github.com/ollama/ollama) |
| Text, tools and images | Qwen3.5 4B; two fallbacks were listed and never needed | 3.3 GB; fallbacks 6.6 and 6.0 GB ([comparison](TECH_STACK.md#model-candidates)) | Apache-2.0 |
| Speech | [faster-whisper](https://pypi.org/project/faster-whisper/) `base`; `small` only with the owner's approval | `base` about 140 MB, fetched once with the command in the README; `small` 0.49 GB | MIT |
| Embeddings | [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) through Transformers (D-046) | 133 MB | MIT |
| Independent verifier | [MiniCheck-Flan-T5-Large](https://huggingface.co/lytang/MiniCheck-Flan-T5-Large) (D-036) | About 3.1 GB | MIT |
| Injection classifier | [deberta-v3-base-prompt-injection-v2](https://huggingface.co/protectai/deberta-v3-base-prompt-injection-v2) (D-040) | 738 MB | Apache-2.0 |
| Model libraries | PyTorch (CPU build), Transformers, safetensors, sentencepiece | PyTorch CPU about 580 MB on disk | BSD-3-Clause and Apache-2.0 |
| PDF | [pypdfium2](https://pypi.org/project/pypdfium2/) | Not checked | BSD-3-Clause and Apache-2.0 |
| DOCX | [python-docx](https://pypi.org/project/python-docx/) | Not checked | MIT |
| Database | SQLite | Included with Python | Public domain |

Unresolved choices are listed in [DECISIONS.md](DECISIONS.md#unresolved). `scripts/setup-models.ps1` downloads the verifier, the classifier and the embedding model at pinned revisions; the app itself never downloads anything.

## Hardware

Development laptop, measured 2026-12-13: Windows 11 Home, Intel i7-13620H (10 cores, 16 threads), 15.7 GB of RAM, NVIDIA RTX 4060 Laptop GPU with 8 GB of memory (7.8 GB free when idle), driver 572.61 with CUDA 12.8, 100 GB of free disk.

Only 4.3 GB of RAM was free with a browser and editor open. Close other programs for model runs, because a model that doesn't fit on the GPU spills into RAM.

| Fact | Source |
|---|---|
| The driver meets Ollama's minimum for Windows (551.61) | [Ollama](https://docs.ollama.com/windows) |
| Ollama defaults to a 4K context below 24 GB of GPU memory | [Ollama](https://docs.ollama.com/context-length) |
| Ollama recommends at least 64K tokens for agents, and a larger context uses more memory | [Ollama](https://docs.ollama.com/context-length) |
| `qwen3.5:4b` with a 16K context runs fully on the GPU, with 4.3 GB of GPU memory in use | [Measured](TECH_STACK.md#gate-a-result) |

| Assumption | Checked on |
|---|---|
| Speech recognition is fast enough on the CPU | Day 2 |

Ollama can also reach cloud-hosted models. Always start it with `OLLAMA_NO_CLOUD=1`, so that only local models can run.

Keep the repository, models and uploads outside folders that sync to the cloud. Ollama's model folder can be moved with `OLLAMA_MODELS`.

## If local models aren't good enough

1. Use schema-constrained output to choose actions instead of built-in tool calling. The model still makes every choice.
2. Try the other model size, then one other local model.
3. Reduce the number of tools and the context per step.
4. If the agent still can't work reliably, stop and bring the evidence to the owner.

Switching to a hosted model or a fixed workflow is not an option on this list.

## Public deployment

Out of scope for v1. The agent needs a GPU-class computer, and no free host has been confirmed to provide one. Contigence is shown through a local demonstration and a recording. Local development must keep working without any hosting even if deployment is added later.

## Safeguards

1. Never attach a payment card to an account used for this project.
2. Tests pass offline, without API keys.
3. `.env.example` must not require any key for a paid service.
4. Adding any external service needs the owner's approval, an entry here and an entry in [DECISIONS.md](DECISIONS.md).
