from decimal import Decimal

from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from .models import Category, Product
from .views import PRODUCTS_CACHE_KEY

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(CACHES=LOCMEM)
class ApiEquivalenceAndQueryCountTests(TestCase):
    """The three endpoints must return identical data; only the query count may differ."""

    N = 25

    @classmethod
    def setUpTestData(cls):
        cats = Category.objects.bulk_create([Category(name=f"Category {i}") for i in range(5)])
        Product.objects.bulk_create([
            Product(category=cats[i % 5], name=f"Product {i}", price=Decimal("10.00") + i,
                    description=f"Description {i}")
            for i in range(cls.N)
        ])

    def setUp(self):
        self.client = APIClient()
        cache.delete(PRODUCTS_CACHE_KEY)

    def get(self, url):
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response.json(), len(ctx.captured_queries)

    def test_normal_endpoint_has_n_plus_one_queries(self):
        data, queries = self.get("/api/normal/")
        self.assertEqual(len(data), self.N)
        self.assertEqual(queries, self.N + 1)

    def test_optimized_endpoint_uses_single_query(self):
        data, queries = self.get("/api/optimized/")
        self.assertEqual(len(data), self.N)
        self.assertEqual(queries, 1)

    def test_cached_endpoint_hits_db_only_on_miss(self):
        _, miss_queries = self.get("/api/cached/")
        _, hit_queries = self.get("/api/cached/")
        self.assertEqual(miss_queries, 1)
        self.assertEqual(hit_queries, 0)

    def test_all_endpoints_return_identical_payload(self):
        normal, _ = self.get("/api/normal/")
        optimized, _ = self.get("/api/optimized/")
        cached, _ = self.get("/api/cached/")
        self.assertEqual(normal, optimized)
        self.assertEqual(optimized, cached)
        self.assertEqual(set(normal[0]), {"id", "name", "price", "description", "category"})
