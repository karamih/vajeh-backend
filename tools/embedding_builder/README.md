# Vajeh embedding builder (offline)

Builds the reference dictionary (words + embeddings) on your own machine. It is **not** part of
the production image. The server only imports the finished files (Phase 03 Step 4 and 06-DEVOPS §5).

Setup (once): `uv sync`, then `uv run python check_env.py` (downloads the model, about 90 MB).
Run everything below from this folder with `uv run python ...`.

## 1. Word lists

```
uv run python prepare_wordlist.py --out data
```
Creates `data/reference_50k.txt` and `data/valid_200k.txt` (about 30-90 s). It also creates
`blocklist.txt` (committed to git) if missing. Add offensive words there, then re-run.

## 2. Embeddings

```
uv run python build_embeddings.py --words data/reference_50k.txt --out out/dict-v1
```
Expect roughly 1-10 minutes for 50k words on a laptop CPU (a progress bar shows the rate).
It checkpoints every 5000 words in `out/dict-v1/.chunks`: if it stops, run the same command again
to resume, or add `--restart` to start over.

## 3. Quality gate (human)

```
uv run python eval_neighbors.py out/dict-v1 --samples ocean king happy
```
Neighbors should look semantically sensible. Record 3 samples in PROGRESS.md.

## Output of step 2
`words.txt`, `embeddings.f32.npy` (N x 384, float32, L2-normalized), `meta.json`, `SHA256SUMS`.
Transfer the folder to the server and import it with `import_valid_words` / `import_embeddings`.