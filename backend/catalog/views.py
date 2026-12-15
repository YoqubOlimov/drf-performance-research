from django.core.cache import cache
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Product
from .serializers import ProductSerializer

PRODUCTS_CACHE_KEY = "catalog:products:v1"
PRODUCTS_CACHE_TTL = 300  # seconds


@api_view(['GET'])
def normal_api(request):
    """Baseline: lazy FK access causes the N+1 query problem."""
    products = Product.objects.all().order_by('id')
    serializer = ProductSerializer(products, many=True)
    return Response(serializer.data)


@api_view(['GET'])
def optimized_api(request):
    """select_related() joins categories into a single query."""
    products = Product.objects.select_related('category').order_by('id')
    serializer = ProductSerializer(products, many=True)
    return Response(serializer.data)


@api_view(['GET'])
def cached_api(request):
    """Optimized query + serialized data cached in Redis (cache-aside)."""
    data = cache.get(PRODUCTS_CACHE_KEY)
    if data is None:
        products = Product.objects.select_related('category').order_by('id')
        data = ProductSerializer(products, many=True).data
        cache.set(PRODUCTS_CACHE_KEY, data, PRODUCTS_CACHE_TTL)
    return Response(data)
