#include "parts/cart/cart.h"
#include "inner.h"
int cart_total(const struct clock *c) { return base_add(c->now(), 1); }
#include "contracts/clock/clock.h"
