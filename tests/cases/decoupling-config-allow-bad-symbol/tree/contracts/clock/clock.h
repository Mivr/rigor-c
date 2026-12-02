#ifndef CLOCK_H
#define CLOCK_H
int clock_now(void);
struct clock { int (*now)(void); };
#endif
