#ifndef CLOCK_H
#define CLOCK_H
long clock_now(void);
struct clock { int (*now)(void); };
#endif
