/* Check the actual observe() from the same C source used by executable tests. */
#define main bench_io_main
#include "frames.c"
#undef main
#include "approved_domain.h"

extern int nondet_int(void);

static struct sample choose(void)
{
    struct sample x = {nondet_int(), nondet_int(), nondet_int(), nondet_int(), nondet_int(), nondet_int()};
    __CPROVER_assume(x.fresh >= 0 && x.fresh <= 1 && x.primary >= 0 && x.primary <= 1 &&
                     x.backup >= 0 && x.backup <= 1 && x.replay >= 0 && x.replay <= 1 &&
                     x.score >= MIN_SCORE && x.score <= MAX_SCORE &&
                     x.cycle >= MIN_CYCLE && x.cycle <= MAX_CYCLE);
    return x;
}

static void check(int step, struct sample x)
{
    __CPROVER_output("stimulus", step, x.fresh, x.primary, x.backup, x.score, x.replay, x.cycle);
    int wanted = -1;
    if (x.fresh == 1 && (x.primary == 1 || x.backup == 1) && x.score >= VALID_LOW && x.score <= VALID_HIGH)
        wanted = x.score;
#if MODEL_ONLY
    int result = (!x.fresh || (!x.primary && !x.backup) || x.score < VALID_LOW || x.score > VALID_HIGH)
                 ? -1 : x.score;
#else
    int result = observe(x);
#endif
    __CPROVER_assert(result == wanted, "frozen product output");
}

void proof(void)
{
    struct sample a = choose();
#if SELECTED
    int route = nondet_int();
    __CPROVER_assume(route >= 0 && route <= 2);
    __CPROVER_assume(route == 1 ? approved_grid(a) : approved_representative(a));
    check(0, a);
    if (route == 2) {
        struct sample b = choose();
        __CPROVER_assume(approved_representative(b));
        check(1, b);
    }
#else
    check(0, a);
    check(1, choose());
#if DEPTH == 3
    check(2, choose());
#endif
#endif
}
