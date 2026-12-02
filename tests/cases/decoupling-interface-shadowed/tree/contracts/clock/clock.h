#ifndef CLOCK_H
#define CLOCK_H
int clock_now(void);
struct clock { int (*now)(void); };
#endif
#define clock_now other
#undef clock
#define nothing 1
#define void int
#define clock_now again
