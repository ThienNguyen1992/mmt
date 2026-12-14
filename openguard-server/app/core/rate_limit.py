"""Khởi tạo bộ giới hạn tần suất gọi API (rate limiter) theo địa chỉ IP nguồn."""

from slowapi import Limiter
from slowapi.util import get_remote_address

# Thể hiện Limiter dùng chung cho các endpoint chống spam và brute-force
limiter = Limiter(key_func=get_remote_address)
