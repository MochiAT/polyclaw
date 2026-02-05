import random

def generate_ticks(start_price: float, steps: int = 20, volatility: float = 0.03):
    price = start_price
    for _ in range(steps):
        move = random.uniform(-volatility, volatility)
        price = max(0.01, min(0.99, price * (1 + move)))
        yield round(price, 4)
