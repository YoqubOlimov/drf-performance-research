
from decimal import Decimal
import random

from django.core.management.base import BaseCommand
from catalog.models import Category, Product


class Command(BaseCommand):
    help = "Generate benchmark test data"

    def add_arguments(self, parser):
        parser.add_argument(
            "--count",
            type=int,
            default=10000,
            help="Number of products to create",
        )

        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing products and categories",
        )

    def handle(self, *args, **kwargs):
        count = kwargs["count"]
        reset = kwargs["reset"]

        if count < 1:
            self.stderr.write("Count must be greater than zero.")
            return

        if reset:
            Product.objects.all().delete()
            Category.objects.all().delete()

        if not Category.objects.exists():
            Category.objects.bulk_create([
                Category(name=f"Category {i}")
                for i in range(1, 101)
            ])

        categories = list(Category.objects.all())

        if len(categories) < 1:
            self.stderr.write("No categories available.")
            return

        products = [
            Product(
                category=random.choice(categories),
                name=f"Product {i}",
                price=Decimal(random.randint(10, 1000)),
                description=f"Description for product {i}",
            )
            for i in range(1, count + 1)
        ]

        Product.objects.bulk_create(
            products,
            batch_size=1000,
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"{count} products created successfully!"
            )
        )

        self.stdout.write(
            f"Total products: {Product.objects.count()}"
        )
        self.stdout.write(
            f"Total categories: {Category.objects.count()}"
        )
