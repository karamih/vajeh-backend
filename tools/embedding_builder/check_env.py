"""Environment smoke test for the offline builder.

uv run python check_env.py              # full check, downloads the model (~90 MB) once
uv run python check_env.py --skip-model # imports and word list only
"""

import platform
import sys

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"


def main() -> None:
    import numpy
    import sentence_transformers
    import torch
    import wordfreq

    print(f"python               {platform.python_version()}")
    print(f"numpy                {numpy.__version__}")
    print(f"torch                {torch.__version__}")
    print(f"sentence-transformers {sentence_transformers.__version__}")
    print(f"wordfreq             {wordfreq.__name__} OK")
    print("top 5 english words ", wordfreq.top_n_list("en", 5))

    if "--skip-model" in sys.argv:
        print("model check skipped")
        return

    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(MODEL_ID, device="cpu")
    vectors = model.encode(["ocean"], normalize_embeddings=True)
    norm = float(numpy.linalg.norm(vectors[0]))
    print(f"embedding shape      {vectors.shape}, L2 norm {norm:.4f}")
    assert vectors.shape == (1, 384), "unexpected embedding dimension"
    assert abs(norm - 1.0) < 1e-3, "vector is not L2-normalized"
    print("ALL OK")


if __name__ == "__main__":
    main()
