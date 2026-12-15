import json
import matplotlib.pyplot as plt
import numpy as np

results = {
    "INDEX": {
        "mean": 0.0342,
        "median": 0.022,
        "p95": 0.059,
    },
    "BITMAP": {
        "mean": 0.0450,
        "median": 0.035,
        "p95": 0.108,
    },
    "SEQUENTIAL": {
        "mean": 0.4603,
        "median": 0.406,
        "p95": 0.866,
    },
}

methods = list(results.keys())

# 1. Mean execution time
means = [results[m]["mean"] for m in methods]

plt.figure(figsize=(9, 5))
plt.bar(methods, means)
plt.ylabel("Execution Time (ms)")
plt.xlabel("Scan Strategy")
plt.title("PostgreSQL Server-Side Scan Performance")
plt.tight_layout()
plt.savefig("index_server_mean.png", dpi=300)
plt.close()

# 2. Median execution time
medians = [results[m]["median"] for m in methods]

plt.figure(figsize=(9, 5))
plt.bar(methods, medians)
plt.ylabel("Execution Time (ms)")
plt.xlabel("Scan Strategy")
plt.title("Median Execution Time Comparison")
plt.tight_layout()
plt.savefig("index_server_median.png", dpi=300)
plt.close()

# 3. P95 execution time
p95_values = [results[m]["p95"] for m in methods]

plt.figure(figsize=(9, 5))
plt.bar(methods, p95_values)
plt.ylabel("Execution Time (ms)")
plt.xlabel("Scan Strategy")
plt.title("P95 Execution Time Comparison")
plt.tight_layout()
plt.savefig("index_server_p95.png", dpi=300)
plt.close()

print("All benchmark graphs generated successfully.")
