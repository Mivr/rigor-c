#ifndef CLOCK_H  
#define CLOCK_H  
int clock_now(/* none */ void);  
struct clock { int (*now)(/* none */ void); };  
#endif  
