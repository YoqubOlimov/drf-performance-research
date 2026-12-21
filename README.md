# Database Access Optimization in Django REST Framework

> 🇬🇧 **English summary** · 🇺🇿 O'zbekcha to'liq matn quyida

An experimental study of three techniques for speeding up DRF APIs on **PostgreSQL 16** with **10 000 products**: B-tree **indexing**, eliminating **N+1 queries** with `select_related`, and **Redis caching**. Every mode was measured with 90 paired runs and analysed with the Wilcoxon signed-rank test, bootstrap 95% CIs and Holm–Bonferroni correction.

| Comparison | Speed-up |
|---|---|
| Index Scan vs Sequential Scan | **17.3×** |
| `select_related` vs N+1 (ORM: 10 001 → 1 SQL query) | **30.2×** |
| `select_related` vs N+1 (full API response) | **18.8×** |
| Redis cache vs N+1 (API) | **119×** |

<p align="center"><img src="backend/catalog/benchmarks/figures/paper/fig3_overview.png" width="720" alt="Results overview" /></p>

Stack: Python 3.12 · Django 5.2 · DRF 3.16 · PostgreSQL 16 · Redis 7 · Docker · matplotlib/scipy. Raw measurements (CSV) and analysis (JSON) are in `backend/catalog/benchmarks/results/`.

---

## Django REST Framework ilovalarida ma'lumotlar bazasiga murojaatni optimallashtirish

Indekslash, N+1 muammosi (`select_related`) va Redis keshlashning eksperimental tahlili.
Ilmiy maqola: [`paper/Maqola_DRF_optimallashtirish.docx`](paper/Maqola_DRF_optimallashtirish.docx).

## Asosiy natijalar

| Taqqoslash | Tezlashish | 95% CI |
|---|---|---|
| Index Scan vs Sequential Scan (PostgreSQL) | 17,3× | 16,8–17,8 |
| `select_related` vs N+1 (ORM, 10 001 → 1 SQL so'rov) | 30,2× | 28,8–31,5 |
| `select_related` vs N+1 (to'liq API javobi) | 18,8× | 18,2–19,5 |
| Redis kesh vs `select_related` (API) | 6,3× | 5,2–7,4 |
| Redis kesh vs N+1 (API) | 119× | 99–139 |

Har bir rejim uchun 90 ta juft o'lchov. Tahlilda Wilcoxon signed-rank testi, bootstrap CI, rank-biserial r va Holm–Bonferroni tuzatishi ishlatilgan. Barcha farqlar ahamiyatli: p < 10⁻¹¹.

## Stek

Python 3.12 · Django 5.2 · DRF 3.16 · PostgreSQL 16 · Redis 7 (Docker)

## Ishga tushirish

```bash
python3.12 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
docker compose up -d            # 5432 band bo'lsa: DB_PORT=5433 docker compose up -d
cd backend
export DB_PORT=5432             # yoki 5433
python manage.py migrate
python manage.py seed_data      # 100 kategoriya, 10 000 mahsulot
python manage.py test catalog
```

## Tajribalar

```bash
cd backend
python manage.py shell -c "from catalog.benchmarks.run_index_server_benchmark import run; run()"  # T1
python manage.py shell -c "from catalog.benchmarks.run_orm_benchmark import run; run()"           # T2
python manage.py shell -c "from catalog.benchmarks.run_api_benchmark import run; run()"           # T3–T4
python catalog/benchmarks/make_paper_figures.py                                                    # grafiklar
```

- Xom o'lchovlar (CSV) va tahlil (JSON): `backend/catalog/benchmarks/results/`
- Grafiklar: `backend/catalog/benchmarks/figures/paper/`

## API manzillari

| Manzil | Tavsif |
|---|---|
| `/api/normal/` | N+1 (optimallashtirilmagan) |
| `/api/optimized/` | `select_related('category')` |
| `/api/cached/` | `select_related` + Redis kesh (TTL 300 s) |

## Muallif / Author

**Yoqubjon Olimov** — Python Backend Developer · [Portfolio](https://yoqubolimov.github.io) · [Telegram](https://t.me/YoqubOlimov)
