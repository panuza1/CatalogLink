import json
import sqlite3
from time import perf_counter

import numpy as np
import psutil
import rapidfuzz
import scipy
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits


def main() -> None:
    started = perf_counter()
    titles = ("Aster X4 128 GB", "Aster X4 graphite 128GB", "Orion bowl", "Orion ceramic bowl")
    with threadpool_limits(limits=1):
        vectors = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), dtype=np.float32
        ).fit_transform(titles)
        similarity = (vectors @ vectors.T).toarray()
        examples = np.array([[similarity[0, 1]], [similarity[2, 3]], [similarity[0, 2]]])
        predicted = (
            LogisticRegression(random_state=42, C=100).fit(examples, [1, 1, 0]).predict(examples)
        )
    if predicted.tolist() != [1, 1, 0] or not np.isfinite(similarity).all():
        raise RuntimeError("fictional CPU fit and scoring smoke check failed")
    print(json.dumps({
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "scikit_learn": sklearn.__version__,
        "rapidfuzz": rapidfuzz.__version__,
        "psutil": psutil.__version__,
        "sqlite": sqlite3.sqlite_version,
        "threads": 1,
        "elapsed_seconds": round(perf_counter() - started, 3),
        "rss_mib": round(psutil.Process().memory_info().rss / (1024 ** 2), 1),
        "result": "pass",
    }, sort_keys=True))


if __name__ == "__main__":
    main()
